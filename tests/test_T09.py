import pytest

from cassini.contracts import Decision as D
from cassini.spend import SpendGuard

PAID = {"free": False, "paidco": True, "other": True}


def guard(caps=None):
    return SpendGuard(PAID, caps)


def test_free_provider_is_allowed_at_zero_cost():
    assert guard().check("free", 0) == D.ALLOW


def test_free_provider_with_a_cost_is_denied():
    assert guard().check("free", 0.01) == D.DENY


def test_unknown_provider_is_denied():
    assert guard({"nope": 5.0}).check("nope", 0) == D.DENY


def test_paid_provider_without_a_cap_is_denied():
    assert guard().check("paidco", 0.25) == D.DENY
    assert guard().check("paidco", 0) == D.DENY


def test_paid_provider_within_cap_is_allowed_up_to_the_cap():
    g = guard({"paidco": 1.0})
    assert g.check("paidco", 0.5) == D.ALLOW
    assert g.check("paidco", 1.0) == D.ALLOW
    assert g.check("paidco", 1.25) == D.DENY


def test_recorded_spend_counts_against_the_cap():
    g = guard({"paidco": 1.0})
    g.record("paidco", 0.75)
    assert g.spent("paidco") == 0.75
    assert g.check("paidco", 0.25) == D.ALLOW
    assert g.check("paidco", 0.5) == D.DENY


def test_caps_are_per_provider():
    g = guard({"paidco": 1.0, "other": 1.0})
    g.record("paidco", 1.0)
    assert g.check("paidco", 0.25) == D.DENY
    assert g.check("other", 0.25) == D.ALLOW


def test_caps_cannot_be_changed_after_construction():
    caps = {"paidco": 1.0}
    g = guard(caps)
    caps["paidco"] = 1000.0
    caps["other"] = 1000.0
    assert g.check("paidco", 5.0) == D.DENY
    assert g.check("other", 0.25) == D.DENY


def test_spent_starts_at_zero():
    assert guard().spent("paidco") == 0.0


def test_negative_costs_are_rejected():
    g = guard({"paidco": 1.0})
    with pytest.raises(ValueError):
        g.check("paidco", -1)
    with pytest.raises(ValueError):
        g.record("paidco", -1)


def test_recording_an_unknown_provider_is_rejected():
    with pytest.raises(ValueError):
        guard().record("nope", 1.0)
