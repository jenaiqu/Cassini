import pytest

from cassini.contracts import Decision as D
from cassini.contracts import Mode as M
from cassini.contracts import PermissionCheck
from cassini.contracts import PermissionRequest as Req
from cassini.contracts import Risk as R
from cassini.contracts import ToolSpec
from cassini.permissions import PermissionBroker, effective_mode, effective_risk

broker = PermissionBroker()

# Expected decisions for a tool that touches the project workspace,
# in mode order: Limited, Normal, Unrestricted, Full Access.
MATRIX = {
    R.REVERSIBLE_LOCAL: (D.ASK, D.ALLOW, D.ALLOW, D.ALLOW),
    R.REVERSIBLE_NOTABLE: (D.ASK, D.ALLOW_AND_FLAG, D.ALLOW, D.ALLOW),
    R.HARD_TO_UNDO: (D.ASK, D.ASK, D.ASK, D.ALLOW_AND_FLAG),
    R.HARD_LIMIT: (D.DENY, D.DENY, D.DENY, D.DENY),
}


def spec(risk, *touches):
    return ToolSpec("tool", "a tool", risk, tuple(touches))


@pytest.mark.parametrize("risk", list(MATRIX))
@pytest.mark.parametrize("mode", list(M))
def test_decision_matrix(risk, mode):
    assert broker.check(Req(spec(risk, "workspace"), mode)) == MATRIX[risk][mode]


@pytest.mark.parametrize("touches", [(), ("scratch",), ("provider",), ("search",), ("scratch", "search")])
def test_limited_mode_allows_safe_local_work(touches):
    assert broker.check(Req(spec(R.REVERSIBLE_LOCAL, *touches), M.LIMITED)) == D.ALLOW


@pytest.mark.parametrize("touch", ["network", "system", "external", "mystery"])
def test_risky_or_unknown_touches_raise_the_risk(touch):
    tool = spec(R.REVERSIBLE_LOCAL, touch)
    assert effective_risk(tool) == R.HARD_TO_UNDO
    assert broker.check(Req(tool, M.NORMAL)) == D.ASK
    assert broker.check(Req(tool, M.FULL_ACCESS)) == D.ALLOW_AND_FLAG


@pytest.mark.parametrize("touch", ["permissions", "audit_log", "credentials", "spend", "public_exposure"])
@pytest.mark.parametrize("mode", list(M))
def test_hard_limit_touches_are_always_denied(touch, mode):
    tool = spec(R.REVERSIBLE_LOCAL, touch)
    assert effective_risk(tool) == R.HARD_LIMIT
    assert broker.check(Req(tool, mode)) == D.DENY


def test_declared_risk_is_never_lowered():
    assert effective_risk(spec(R.HARD_TO_UNDO, "workspace")) == R.HARD_TO_UNDO


def test_task_mode_can_lower_the_mode():
    tool = spec(R.REVERSIBLE_NOTABLE, "workspace")
    assert broker.check(Req(tool, M.UNRESTRICTED, task_mode=M.LIMITED)) == D.ASK
    assert broker.check(Req(tool, M.UNRESTRICTED, task_mode=M.NORMAL)) == D.ALLOW_AND_FLAG


def test_task_mode_cannot_raise_the_mode():
    tool = spec(R.HARD_TO_UNDO, "workspace")
    assert broker.check(Req(tool, M.NORMAL, task_mode=M.FULL_ACCESS)) == D.ASK


def test_effective_mode_helper():
    tool = spec(R.REVERSIBLE_LOCAL)
    assert effective_mode(Req(tool, M.NORMAL)) == M.NORMAL
    assert effective_mode(Req(tool, M.FULL_ACCESS, M.LIMITED)) == M.LIMITED
    assert effective_mode(Req(tool, M.LIMITED, M.FULL_ACCESS)) == M.LIMITED


def test_broker_satisfies_the_contract():
    assert isinstance(broker, PermissionCheck)
