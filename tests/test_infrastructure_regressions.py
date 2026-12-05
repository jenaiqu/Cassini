import math

import pytest

from cassini.brain import SqliteBrain
from cassini.brain_contracts import BrainError
from cassini.contracts import Decision
from cassini.spend import SpendGuard


@pytest.mark.parametrize("field", ["project", "tags"])
@pytest.mark.parametrize("secret", ["AIza" + "a" * 35, "AKIA" + "A" * 16])
def test_case_sensitive_secrets_are_refused_before_normalizing(field, secret):
    with SqliteBrain(":memory:") as brain:
        values = {field: [secret] if field == "tags" else secret}
        with pytest.raises(BrainError, match="secret"):
            brain.remember("a neutral note", **values)
        assert brain.count() == 0
        note = brain.remember("a neutral note")
        with pytest.raises(BrainError, match="secret"):
            brain.update(note.id, tags=[secret])
        assert brain.get(note.id) == note


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, True, "0"])
def test_invalid_costs_cannot_authorize_or_corrupt_spend(value):
    guard = SpendGuard({"p": True}, {"p": 1.0})
    with pytest.raises(ValueError):
        guard.check("p", value)
    with pytest.raises(ValueError):
        guard.record("p", value)
    assert guard.spent("p") == 0.0
    assert guard.check("p", 2.0) is Decision.DENY


@pytest.mark.parametrize("cap", [math.nan, math.inf])
def test_nonfinite_caps_cannot_authorize_paid_calls(cap):
    guard = SpendGuard({"p": True}, {"p": cap})
    assert guard.check("p", 0) is Decision.DENY
