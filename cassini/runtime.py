from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict, replace
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING, Self

from cassini.background_resources import reserve
from cassini.brain import SqliteBrain
from cassini.brain_rules import clean_project, refuse_secrets
from cassini.config import Config, MissingKeyError, ProviderConfig
from cassini.contracts import ModelResponse, Provider, ProviderError
from cassini.conversations import ConversationStore
from cassini.gateway import AllTargetsFailed, Gateway
from cassini.knowledge_types import KnowledgeError
from cassini.ledger import UsageLedger
from cassini.openai_provider import OpenAICompatProvider
from cassini.ratelimit import RateLimiter
from cassini.runtime_context import capacity, memory_budget, prepare, recent_reserve
from cassini.runtime_contracts import (
    Conversation, Interaction, Outcome, RuntimeError, Turn,
)
from cassini.spend import SpendGuard

if TYPE_CHECKING:
    from cassini.knowledge_query import KnowledgeWeb
    from cassini.knowledge_runtime import ExtractionResult, KnowledgeSession
    from cassini.learning import LearningEngine, Proposal
    from cassini.operations import Operations

ProviderFactory = Callable[[ProviderConfig, str | None], Provider]


def _provider(settings: ProviderConfig, key: str | None) -> Provider:
    return OpenAICompatProvider(settings.name, settings.base_url, key, timeout=settings.timeout)


def _private_directory(path: Path) -> None:
    try:
        path.mkdir(mode=0o700, exist_ok=True)
    except FileNotFoundError:
        if path == path.parent:
            raise
        _private_directory(path.parent)
        path.mkdir(mode=0o700, exist_ok=True)


def _private_database(path: Path) -> Path:
    try:
        path.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        if not path.exists():
            raise
    return path


class Quasar:
    def __init__(
        self, data_dir: Path, config: Config | None = None,
        *, provider_factory: ProviderFactory = _provider,
    ) -> None:
        self._lock = RLock()
        self._closed = False
        self._keys: set[str] = set()
        with ExitStack() as stack:
            _private_directory(data_dir)
            self._store = stack.enter_context(ConversationStore(_private_database(data_dir / "conversations.db")))
            self.memory = stack.enter_context(SqliteBrain(_private_database(data_dir / "brain.db")))
            self._ledger = stack.enter_context(UsageLedger(_private_database(data_dir / "usage.db")))
            self._config, self._gateway = self._routing(config, provider_factory)
            self._session: KnowledgeSession | None = None
            self._op_path = data_dir / "conversations.db"
            self._ops: Operations | None = None
            self._resources = stack.pop_all()

    def _routing(
        self, config: Config | None, factory: ProviderFactory,
    ) -> tuple[Config, Gateway]:
        providers = {}
        settings = {}
        for name, provider in config.providers.items() if config else ():
            try:
                key = config.api_key(name)
            except MissingKeyError:
                continue
            if key:
                self._keys.add(key)
            if provider.paid:
                continue
            providers[name] = factory(provider, key)
            settings[name] = provider
        roles = {
            name: tuple(target for target in targets if target.provider in settings)
            for name, targets in (config.roles.items() if config else ())
        }
        free = Config(settings, roles)
        return free, Gateway(
            free, providers, RateLimiter.from_config(free), self._ledger,
            SpendGuard(dict.fromkeys(settings, False)),
        )

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("Quasar is closed.")

    @property
    def operations(self) -> Operations:
        with self._lock:
            self._ensure_open()
            if self._ops is None:
                from cassini.operations import Operations
                self._ops = Operations(self, self._op_path)
            return self._ops

    @property
    def _knowledge(self) -> KnowledgeSession:
        with self._lock:
            self._ensure_open()
            if self._session is None:
                from cassini.knowledge_runtime import KnowledgeSession
                self._session = KnowledgeSession(self.memory, self._contains_key)
            return self._session

    @property
    def knowledge(self) -> KnowledgeWeb:
        self._ensure_open()
        return self._knowledge.web

    @property
    def learning(self) -> LearningEngine:
        self._ensure_open()
        return self._knowledge.learning

    def learn_turn(self, conversation_id: str, turn_id: int, *, project: str | None = None) -> list[Proposal]:
        with self._lock:
            self._ensure_open()
            conv = self._store.get(conversation_id)
            if clean_project(project) != conv.project:
                raise KnowledgeError("Conversation unavailable in the selected project.")
            return self._knowledge.process_turn(self.history(conv.id, 100), turn_id, conv.id, conv.project)

    def extract(self, text: str, *, project: str | None = None, request_id: str,
                reference: str = "operator-selected document") -> ExtractionResult:
        with self._lock, reserve(self._op_path.parent, background=False):
            self._ensure_open()
            if not self._config.roles.get("extract"):
                raise KnowledgeError("A free extraction role is required.")
            return self._knowledge.extract(text, request_id=request_id, project=project,
                                           reference=reference, gateway=self._gateway)

    def extraction_status(self, request_id: str, *, project: str | None = None) -> dict:
        return self._knowledge.extraction_status(request_id, project)

    def conversations(self) -> list[Conversation]:
        with self._lock:
            self._ensure_open()
            return self._store.conversations()

    def history(self, conversation_id: str, limit: int = 20) -> list[Turn]:
        with self._lock:
            self._ensure_open()
            return self._store.history(conversation_id, limit)

    def status(self) -> dict[str, object]:
        with self._lock:
            self._ensure_open()
            return {
                "conversations": self._store.count(),
                "memories": self.memory.count(),
                "available_roles": sorted(name for name, targets in self._config.roles.items() if targets),
                "ledger_errors": self._gateway.ledger_errors,
                "knowledge_context_errors": self._session.context_errors if self._session else 0,
            }

    def _validate(self, turn: Interaction) -> None:
        if not isinstance(turn.text, str) or not turn.text.strip():
            raise RuntimeError("A nonempty request is required.")
        if not isinstance(turn.role, str) or not turn.role.strip():
            raise RuntimeError("A role is required.")
        if type(turn.max_tokens) is not int or turn.max_tokens < 1:
            raise RuntimeError("max_tokens must be a positive integer.")
        if turn.temperature is not None and (
            type(turn.temperature) not in (int, float) or not 0 <= turn.temperature <= 2
        ):
            raise RuntimeError("temperature must be between 0 and 2.")
        clean_project(turn.project)
        if self._contains_key(turn.text, turn.project or ""):
            raise RuntimeError("The interaction contains a configured credential.")
        refuse_secrets(turn.text)

    def _start(self, turn: Interaction) -> tuple[Conversation, list[Turn], int]:
        project = clean_project(turn.project)
        if turn.conversation_id is None:
            conversation = self._store.create(project)
            history = []
        else:
            conversation = self._store.get(turn.conversation_id)
            if project is not None and project != conversation.project:
                raise RuntimeError("The conversation belongs to a different project scope.")
            history = self._store.history(conversation.id)
        return conversation, history, self._store.start(conversation.id, turn.text)

    def _infer(self, turn: Interaction, conversation: Conversation, history: list[Turn]) -> Outcome:
        targets = self._config.roles.get(turn.role, ())
        if not targets:
            return Outcome(conversation.id, error="no_free_target")
        try:
            cap = capacity(turn, tuple(target.context_limit for target in targets))
        except RuntimeError:
            return Outcome(conversation.id, error="context_capacity")
        try:
            budget = memory_budget(turn, cap)
            memory, memory_ms = self._knowledge.context(
                turn.text, conversation.project, budget, recent_reserve(turn, cap, history, budget))
        except Exception:
            return Outcome(conversation.id, error="memory_unavailable")
        request, stats = prepare(
            turn, history, cap, memory, memory_ms, contains_key=self._contains_key,
        )
        if any(self._contains_key(msg.content) for msg in request.messages):
            return Outcome(conversation.id, error="credential_context", context=stats)
        try:
            response = self._gateway.complete(request, task_id=conversation.id)
        except AllTargetsFailed as exc:
            context_only = exc.attempts and all(
                item.reason == "request_too_large" for item in exc.attempts
            )
            error = "context_capacity" if context_only else "targets_exhausted"
            return Outcome(conversation.id, error=error, retry_after=exc.retry_after, context=stats)
        except ProviderError:
            return Outcome(conversation.id, error="provider_failed", context=stats)
        except Exception:
            return Outcome(conversation.id, error="inference_unavailable", context=stats)
        if not isinstance(response, ModelResponse) or not isinstance(response.text, str):
            return Outcome(conversation.id, error="invalid_response", context=stats)
        if not response.text.strip():
            return Outcome(conversation.id, error="invalid_response", context=stats)
        response = replace(
            response, text=self._redact(response.text),
            finish_reason=self._redact(response.finish_reason) if response.finish_reason else None,
        )
        return Outcome(conversation.id, response=response, context=stats)

    def _contains_key(self, *values: str) -> bool:
        return any(key in value for key in self._keys for value in values)

    def _redact(self, text: str) -> str:
        for key in sorted(self._keys, key=len, reverse=True):
            text = text.replace(key, "[redacted]")
        return text

    def submit(self, interaction: Interaction) -> Outcome:
        with self._lock, reserve(self._op_path.parent, background=False):
            self._ensure_open()
            self._validate(interaction)
            try:
                conversation, history, turn_id = self._start(interaction)
            except (RuntimeError, ValueError):
                raise
            except Exception:
                raise RuntimeError("Could not save the incoming interaction.") from None
            previous_errors = self._gateway.ledger_errors
            outcome = self._infer(interaction, conversation, history)
            outcome = replace(outcome, ledger_errors=self._gateway.ledger_errors - previous_errors)
            try:
                self._store.finish(
                    conversation.id, turn_id,
                    reply=outcome.response.text if outcome.response else None,
                    diagnostics=asdict(outcome.context) if outcome.context else None,
                )
            except Exception:
                return replace(outcome, persistence_error=True)
            return outcome

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._resources.close()

    def __enter__(self) -> Self:
        self._ensure_open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
