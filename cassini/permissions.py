"""Permission broker: decides whether a tool call may run.

Pure code. The model's opinion about risk is never an input.

A tool declares what it touches, but the declaration is only a claim. Names are
compared after normalising case, spaces, dashes and a trailing "s", so
"Credentials", "audit-log" and "credential" cannot dodge a hard limit. A tool that
declares something unknown fails closed (it is treated as hard to undo). A tool that
declares nothing touches nothing, and keeps its declared risk.
"""
from __future__ import annotations

import re

from cassini.contracts import Decision, Mode, PermissionRequest, Risk, ToolSpec

HARD_LIMIT_TOUCHES = frozenset({"permissions", "audit_log", "credentials", "spend", "public_exposure"})
SAFE_TOUCHES = frozenset({"scratch", "workspace", "provider", "search"})
LIMITED_TOUCHES = frozenset({"scratch", "provider", "search"})

ALLOW, FLAG, ASK, DENY = (
    Decision.ALLOW,
    Decision.ALLOW_AND_FLAG,
    Decision.ASK,
    Decision.DENY,
)

# Decisions by effective mode (Limited, Normal, Unrestricted, Full Access).
_TABLE = {
    Risk.REVERSIBLE_NOTABLE: (ASK, FLAG, ALLOW, ALLOW),
    Risk.HARD_TO_UNDO: (ASK, ASK, ASK, FLAG),
}

_NOT_ALNUM = re.compile(r"[^a-z0-9]")


def _canon(name: object) -> str:
    """Lower case, letters and digits only, no trailing 's'."""
    return _NOT_ALNUM.sub("", str(name).casefold()).rstrip("s")


_HARD = frozenset(_canon(name) for name in HARD_LIMIT_TOUCHES)
_SAFE = frozenset(_canon(name) for name in SAFE_TOUCHES)
_LIMITED = frozenset(_canon(name) for name in LIMITED_TOUCHES)


def _touches(spec: ToolSpec) -> frozenset[str]:
    raw = spec.touches
    if isinstance(raw, str):  # a bare string is one name, not a set of letters
        raw = (raw,)
    return frozenset(_canon(name) for name in raw)


def effective_mode(request: PermissionRequest) -> Mode:
    """The task can lower the mode but never raise it."""
    if request.task_mode is None:
        return Mode(request.mode)
    return Mode(min(request.mode, request.task_mode))


def effective_risk(spec: ToolSpec) -> Risk:
    """Declared risk, raised by what the tool touches. Unknown touches fail closed."""
    touches = _touches(spec)
    if touches & _HARD:
        return Risk.HARD_LIMIT
    risk = Risk(spec.risk)
    if touches - _SAFE:
        risk = Risk(max(risk, Risk.HARD_TO_UNDO))
    return risk


class PermissionBroker:
    def check(self, request: PermissionRequest) -> Decision:
        risk = effective_risk(request.tool)
        mode = effective_mode(request)
        if risk == Risk.HARD_LIMIT:
            return DENY
        if risk == Risk.REVERSIBLE_LOCAL:
            outside_limited = not _touches(request.tool) <= _LIMITED
            return ASK if mode == Mode.LIMITED and outside_limited else ALLOW
        return _TABLE[risk][mode]
