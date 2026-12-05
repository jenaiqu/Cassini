from dataclasses import dataclass
from typing import Protocol

from cassini.contracts import ModelResponse


class RuntimeError(ValueError):
    """An invalid operation or an unavailable runtime resource."""


@dataclass(frozen=True)
class Interaction:
    text: str
    role: str
    conversation_id: str | None = None
    project: str | None = None
    max_tokens: int = 256
    temperature: float | None = None


@dataclass(frozen=True)
class Conversation:
    id: str
    project: str | None


@dataclass(frozen=True)
class Turn:
    id: int
    request: str
    status: str
    reply: str | None = None


@dataclass(frozen=True)
class ContextStats:
    estimated_tokens: int
    history_turns: int
    memory_chars: int
    context_ms: float
    memory_ms: float


@dataclass(frozen=True)
class Outcome:
    conversation_id: str
    response: ModelResponse | None = None
    error: str | None = None
    retry_after: float | None = None
    context: ContextStats | None = None
    persistence_error: bool = False
    ledger_errors: int = 0


class Runtime(Protocol):
    def submit(self, interaction: Interaction) -> Outcome: ...

    def conversations(self) -> list[Conversation]: ...

    def history(self, conversation_id: str, limit: int = 20) -> list[Turn]: ...

    def close(self) -> None: ...
