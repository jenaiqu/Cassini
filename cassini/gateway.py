import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from cassini.config import Config, RoleTarget
from cassini.contracts import (
    Decision, ModelRequest, ModelResponse, Provider, ProviderError, RateLimitError, Usage,
)
from cassini.ledger import UsageLedger
from cassini.ratelimit import RateLimiter
from cassini.spend import SpendGuard


class GatewayError(Exception):
    pass


@dataclass(frozen=True)
class Attempt:
    provider: str
    model: str
    reason: str


class AllTargetsFailed(GatewayError):
    def __init__(self, attempts: list[Attempt], retry_after: float | None) -> None:
        super().__init__("all targets failed")
        self.attempts = attempts
        self.retry_after = retry_after


def estimate_tokens(request: ModelRequest) -> int:
    characters = sum(len(message.content) for message in request.messages)
    return (characters + 3) // 4 + (request.max_tokens or 0)


class Gateway:
    def __init__(
        self, config: Config, providers: Mapping[str, Provider], limiter: RateLimiter,
        ledger: UsageLedger, spend: SpendGuard,
        cost_fn: Callable[[str, str, Usage], float] | None = None,
        *,
        on_attempt: Callable[[str | None, Attempt], None] | None = None,
    ) -> None:
        for targets in config.roles.values():
            for target in targets:
                if target.provider not in providers:
                    raise ValueError(f"no implementation for provider {target.provider!r}")
        self._config = config
        self._providers = dict(providers)
        self._limiter = limiter
        self._ledger = ledger
        self._spend = spend
        self._cost_fn = cost_fn
        self._on_attempt = on_attempt
        self._spend_blocked: set[str] = set()
        self.ledger_errors = 0

    def _notify(self, task_id: str | None, attempt: Attempt) -> None:
        if self._on_attempt is not None:
            try:
                self._on_attempt(task_id, attempt)
            except Exception:
                pass

    def _record(
        self, target: RoleTarget, role: str, task_id: str | None, usage: Usage,
        *, ok: bool, cost: float = 0.0,
    ) -> None:
        try:
            self._ledger.record(
                provider=target.provider, model=target.model, role=role,
                task_id=task_id, usage=usage, ok=ok, cost_usd=cost,
            )
        except Exception:
            self.ledger_errors += 1

    def _penalty(self, provider: str, error: ProviderError) -> float | None:
        if error.status == 401:
            self._limiter.penalize(provider, 300)
            return None
        if error.status in (403, 413):
            return None
        hint = error.retry_after
        if hint is not None and math.isfinite(hint) and hint >= 0:
            wait = min(hint, 3600)
        elif isinstance(error, RateLimitError) or error.status == 429:
            wait = 30.0
        else:
            return None
        self._limiter.penalize(provider, wait)
        return wait

    def _charge(self, target: RoleTarget, usage: Usage) -> float:
        cost = 0.0
        try:
            if self._cost_fn is not None:
                price = self._cost_fn(target.provider, target.model, usage)
                if type(price) not in (int, float) or price < 0 or not math.isfinite(price):
                    raise ValueError("invalid price")
                cost = price
                self._spend.record(target.provider, cost)
        except Exception:
            self._spend_blocked.add(target.provider)
        return cost

    def _skip_reason(self, target: RoleTarget, paid: bool, tokens: int) -> str | None:
        provider = target.provider
        if provider in self._spend_blocked or (
            paid and (self._cost_fn is None or self._spend.check(provider, 0.0) != Decision.ALLOW)
        ):
            return "spend_blocked"
        limit = getattr(target, "context_limit", None)
        return "request_too_large" if limit is not None and tokens > limit else None

    def _record_response(self, target, role, task_id, response, paid):
        cost = self._charge(target, response.usage) if paid else 0.0
        usable = isinstance(response, ModelResponse) and isinstance(response.text, str) and bool(response.text.strip())
        self._record(target, role, task_id, response.usage, ok=usable, cost=cost)

    def complete(self, request: ModelRequest, task_id: str | None = None) -> ModelResponse:
        role = request.role_name
        if role not in self._config.roles:
            raise GatewayError(f"unknown role {role!r}")
        tokens = estimate_tokens(request)
        attempts = []
        waits = []
        for target in self._config.roles[role]:
            provider, model = target.provider, target.model
            paid = self._config.providers[provider].paid
            reason = self._skip_reason(target, paid, tokens)
            if reason is None:
                wait = self._limiter.try_acquire(provider, tokens)
                if wait > 0:
                    reason = "rate_limited"
                    if math.isfinite(wait):
                        waits.append(wait)
            if reason is None:
                try:
                    response = self._providers[provider].complete(model, request)
                except ProviderError as exc:
                    self._record(target, role, task_id, Usage(0, 0), ok=False)
                    wait = self._penalty(provider, exc)
                    if wait is not None:
                        waits.append(wait)
                    reason = "provider_error" if exc.retryable else {
                        401: "auth_failed", 403: "auth_failed", 404: "model_not_found",
                        413: "request_too_large",
                    }.get(exc.status)
                    if reason is None:
                        self._notify(task_id, Attempt(provider, model, "provider_error"))
                        raise
                else:
                    self._record_response(target, role, task_id, response, paid)
                    return response
            attempt = Attempt(provider, model, reason)
            attempts.append(attempt)
            self._notify(task_id, attempt)
        raise AllTargetsFailed(attempts, min(waits, default=None))
