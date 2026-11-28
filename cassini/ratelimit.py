import math
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Lock

from cassini.config import Config


@dataclass(frozen=True)
class Limits:
    rpm: int | None = None
    tpm: int | None = None


class RateLimiter:
    def __init__(
        self, limits: Mapping[str, Limits], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limits = dict(limits)
        self._clock = clock
        self._entries: dict[str, deque[tuple[float, int]]] = {
            provider: deque() for provider in limits
        }
        self._lock = Lock()
        self._blocked_until: dict[str, float] = {}

    @classmethod
    def from_config(
        cls, config: Config, clock: Callable[[], float] = time.monotonic
    ) -> "RateLimiter":
        return cls(
            {name: Limits(item.rpm, item.tpm) for name, item in config.providers.items()},
            clock,
        )

    def penalize(self, provider: str, seconds: float) -> None:
        if provider not in self._limits:
            raise ValueError(f"unknown provider {provider!r}")
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("penalty must be finite and nonnegative")
        if seconds:
            with self._lock:
                deadline = self._clock() + seconds
                self._blocked_until[provider] = max(
                    deadline, self._blocked_until.get(provider, deadline)
                )

    def try_acquire(self, provider: str, tokens: int) -> float:
        if provider not in self._limits:
            raise ValueError(f"unknown provider {provider!r}")
        if tokens < 0:
            raise ValueError("tokens must be nonnegative")
        rpm, tpm = self._limits[provider].rpm, self._limits[provider].tpm
        if rpm == 0 or (tpm is not None and tokens > tpm):
            return math.inf
        with self._lock:
            now = self._clock()
            remaining = self._blocked_until.get(provider, now) - now
            if remaining > 0:
                return remaining
            if rpm is None and tpm is None:
                return 0.0
            entries = self._entries[provider]
            while entries and now - entries[0][0] >= 60:
                entries.popleft()

            wait = 0.0
            if rpm is not None and len(entries) >= rpm:
                wait = 60.0 - (now - entries[len(entries) - rpm][0])

            if tpm is not None:
                excess = sum(count for _, count in entries) + tokens - tpm
                if excess > 0:
                    for timestamp, count in entries:
                        excess -= count
                        if excess <= 0:
                            wait = max(wait, 60.0 - (now - timestamp))
                            break

            if wait == 0:
                entries.append((now, tokens))
            return wait
