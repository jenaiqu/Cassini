"""T19: the permission broker cannot be talked out of a hard limit by spelling or
typing, and its normal decisions are unchanged."""
import pytest

from cassini.contracts import Decision, Mode, PermissionRequest, Risk, ToolSpec
from cassini.permissions import PermissionBroker, effective_mode, effective_risk

ALLOW, FLAG, ASK, DENY = (
    Decision.ALLOW, Decision.ALLOW_AND_FLAG, Decision.ASK, Decision.DENY,
)
MODES = (Mode.LIMITED, Mode.NORMAL, Mode.UNRESTRICTED, Mode.FULL_ACCESS)


def decide(touches, risk=Risk.REVERSIBLE_LOCAL, mode=Mode.NORMAL, task_mode=None):
    spec = ToolSpec("tool", "a tool", risk, touches)
    return PermissionBroker().check(PermissionRequest(spec, mode, task_mode))


def row(touches, risk):
    return tuple(decide(touches, risk, mode) for mode in MODES)


# --- hard limits cannot be dodged -----------------------------------------------------

HARD_SPELLINGS = [
    "credentials", "Credentials", " credentials ", "credential", "CREDENTIALS",
    "audit_log", "audit-log", "Audit Log", "auditlog", "audit logs",
    "public_exposure", "public exposure", "Public-Exposure",
    "permissions", "permission", "Permissions",
    "spend", "SPEND", " Spend ",
]


@pytest.mark.parametrize("name", HARD_SPELLINGS)
@pytest.mark.parametrize("risk", [Risk.REVERSIBLE_LOCAL, Risk.REVERSIBLE_NOTABLE, Risk.HARD_TO_UNDO])
def test_every_spelling_of_a_hard_limit_is_denied_in_every_mode(name, risk):
    assert row((name,), risk) == (DENY, DENY, DENY, DENY)


def test_a_bare_string_is_one_name_not_a_set_of_letters():
    assert row("credentials", Risk.REVERSIBLE_LOCAL) == (DENY, DENY, DENY, DENY)
    assert row("workspace", Risk.REVERSIBLE_LOCAL) == (ASK, ALLOW, ALLOW, ALLOW)


def test_one_hard_limit_among_safe_touches_still_denies():
    assert decide(("workspace", "Credentials"), mode=Mode.FULL_ACCESS) == DENY


def test_a_declared_hard_limit_risk_is_always_denied():
    assert row(("scratch",), Risk.HARD_LIMIT) == (DENY, DENY, DENY, DENY)
    assert effective_risk(ToolSpec("t", "d", Risk.HARD_LIMIT, ())) == Risk.HARD_LIMIT


# --- odd or unknown touches fail closed; declaring nothing is left alone ------------------------

def test_a_tool_that_declares_no_touches_keeps_its_declared_risk():
    assert row((), Risk.REVERSIBLE_LOCAL) == (ALLOW, ALLOW, ALLOW, ALLOW)
    assert row((), Risk.REVERSIBLE_NOTABLE) == (ASK, FLAG, ALLOW, ALLOW)
    assert effective_risk(ToolSpec("t", "d", Risk.REVERSIBLE_LOCAL, ())) == Risk.REVERSIBLE_LOCAL


@pytest.mark.parametrize("touches", [("network",), ("shell",), ("workspace", "network"), (None,), (5,), ("",)])
def test_unknown_touches_are_hard_to_undo(touches):
    assert row(touches, Risk.REVERSIBLE_LOCAL) == (ASK, ASK, ASK, FLAG)


# --- harmless spelling variations of safe names still work ---------------------------------

@pytest.mark.parametrize("name", ["Workspace", " workspace ", "WORKSPACE"])
def test_safe_names_ignore_case_and_spaces(name):
    assert row((name,), Risk.REVERSIBLE_LOCAL) == (ASK, ALLOW, ALLOW, ALLOW)


@pytest.mark.parametrize("name", ["scratch", "Scratch", "search", "Search", "provider", "providers"])
def test_limited_mode_allows_the_limited_names(name):
    assert decide((name,), mode=Mode.LIMITED) == ALLOW


# --- everything that was already true, still true ---------------------------------------------

def test_the_decision_table_is_unchanged():
    assert row(("workspace",), Risk.REVERSIBLE_NOTABLE) == (ASK, FLAG, ALLOW, ALLOW)
    assert row(("workspace",), Risk.HARD_TO_UNDO) == (ASK, ASK, ASK, FLAG)
    assert row(("scratch", "search"), Risk.REVERSIBLE_LOCAL) == (ALLOW, ALLOW, ALLOW, ALLOW)


def test_a_task_can_lower_the_mode_but_never_raise_it():
    notable = Risk.REVERSIBLE_NOTABLE
    assert decide(("workspace",), notable, Mode.FULL_ACCESS, Mode.LIMITED) == ASK
    assert decide(("workspace",), notable, Mode.LIMITED, Mode.FULL_ACCESS) == ASK
    assert effective_mode(
        PermissionRequest(ToolSpec("t", "d", notable, ("workspace",)), Mode.NORMAL, Mode.UNRESTRICTED)
    ) == Mode.NORMAL
