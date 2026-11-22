"""Permission broker: decides whether a tool call may run.

Pure code. The model's opinion about risk is never an input.
"""
from __future__ import annotations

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


def effective_mode(request: PermissionRequest) -> Mode:
    """The task can lower the mode but never raise it."""
    if request.task_mode is None:
        return Mode(request.mode)
    return Mode(min(request.mode, request.task_mode))


def effective_risk(spec: ToolSpec) -> Risk:
    """Declared risk, raised by what the tool touches. Unknown touches fail closed."""
    touches = set(spec.touches)
    if touches & HARD_LIMIT_TOUCHES:
        return Risk.HARD_LIMIT
    risk = Risk(spec.risk)
    if touches - SAFE_TOUCHES:
        risk = Risk(max(risk, Risk.HARD_TO_UNDO))
    return risk


class PermissionBroker:
    def check(self, request: PermissionRequest) -> Decision:
        risk = effective_risk(request.tool)
        mode = effective_mode(request)
        if risk == Risk.HARD_LIMIT:
            return DENY
        if risk == Risk.REVERSIBLE_LOCAL:
            outside_limited = not set(request.tool.touches) <= LIMITED_TOUCHES
            return ASK if mode == Mode.LIMITED and outside_limited else ALLOW
        return _TABLE[risk][mode]
