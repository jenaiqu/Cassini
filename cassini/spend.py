"""Spend guard: paid providers are blocked unless the owner set a cap for them."""
from __future__ import annotations

from sys import float_info
from types import MappingProxyType
from typing import Mapping

from cassini.contracts import Decision


def _valid_amount(value: float) -> bool:
    return type(value) in (int, float) and 0 <= value <= float_info.max


class SpendGuard:
    """`paid` maps provider name to whether it costs money. `caps` maps a paid
    provider to the owner's authorized spend in USD. There is no way to change
    caps after construction."""

    def __init__(self, paid: Mapping[str, bool], caps: Mapping[str, float] | None = None) -> None:
        self._paid = MappingProxyType(dict(paid))
        self._caps = MappingProxyType(dict(caps or {}))
        self._spent: dict[str, float] = {}

    def spent(self, provider: str) -> float:
        return self._spent.get(provider, 0.0)

    def check(self, provider: str, cost_usd: float) -> Decision:
        if not _valid_amount(cost_usd):
            raise ValueError("cost must be a finite nonnegative number")
        if provider not in self._paid:
            return Decision.DENY
        if not self._paid[provider]:
            return Decision.ALLOW if cost_usd == 0 else Decision.DENY
        cap = self._caps.get(provider)
        if cap is None or not _valid_amount(cap) or self.spent(provider) + cost_usd > cap:
            return Decision.DENY
        return Decision.ALLOW

    def record(self, provider: str, cost_usd: float) -> None:
        if not _valid_amount(cost_usd) or provider not in self._paid:
            raise ValueError("invalid spend record")
        self._spent[provider] = self.spent(provider) + cost_usd
