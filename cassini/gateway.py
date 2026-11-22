import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from cassini.config import Config
from cassini.contracts import Decision, ModelRequest, ModelResponse, Provider, ProviderError, Usage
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
            cost_fn = self._cost_fn if paid else None
            if paid and (cost_fn is None or self._spend.check(provider, 0.0) != Decision.ALLOW):
                attempts.append(Attempt(provider, model, "spend_blocked"))
                continue
            wait = self._limiter.try_acquire(provider, tokens)
            if wait > 0:
                attempts.append(Attempt(provider, model, "rate_limited"))
                if math.isfinite(wait):
                    waits.append(wait)
                continue
            try:
                response = self._providers[provider].complete(model, request)
            except ProviderError as exc:
                self._ledger.record(
                    provider=provider, model=model, role=role, usage=Usage(0, 0),
                    ok=False, task_id=task_id,
                )
                if not exc.retryable:
                    raise
                attempts.append(Attempt(provider, model, "provider_error"))
                continue
            cost = cost_fn(provider, model, response.usage) if cost_fn is not None else 0.0
            self._ledger.record(
                provider=provider, model=model, role=role, usage=response.usage,
                cost_usd=cost, task_id=task_id,
            )
            if paid:
                self._spend.record(provider, cost)
            return response
        raise AllTargetsFailed(attempts, min(waits, default=None))
