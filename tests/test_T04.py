import datetime as dt
import sqlite3

import pytest

from cassini.contracts import Usage
from cassini.ledger import LedgerError, LedgerTotal, UsageLedger


class Clock:
    def __init__(self):
        self.now = dt.datetime(2026, 11, 20, 23, 0, 0, tzinfo=dt.timezone.utc)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def ledger(clock):
    with UsageLedger(":memory:", clock=clock) as led:
        yield led


def rec(led, provider="groq", model="m", role="fast", usage=Usage(100, 50), **kw):
    led.record(provider=provider, model=model, role=role, usage=usage, **kw)


def test_totals_group_by_provider_and_day(ledger, clock):
    rec(ledger, "groq", usage=Usage(100, 50))
    rec(ledger, "groq", usage=Usage(200, 100))
    rec(ledger, "nvidia", usage=Usage(10, 5))
    clock.now += dt.timedelta(hours=2)
    rec(ledger, "groq", usage=Usage(1, 1))
    assert ledger.totals() == [
        LedgerTotal("groq", "2026-11-20", 2, 0, 300, 150, 0.0),
        LedgerTotal("nvidia", "2026-11-20", 1, 0, 10, 5, 0.0),
        LedgerTotal("groq", "2026-11-21", 1, 0, 1, 1, 0.0),
    ]


def test_totals_can_be_filtered(ledger, clock):
    rec(ledger, "groq")
    rec(ledger, "nvidia")
    clock.now += dt.timedelta(hours=2)
    rec(ledger, "groq")
    assert [t.provider for t in ledger.totals(day="2026-11-20")] == ["groq", "nvidia"]
    assert [t.day for t in ledger.totals(provider="groq")] == ["2026-11-20", "2026-11-21"]
    assert ledger.totals(day="2030-01-01") == []


def test_failed_calls_are_counted(ledger):
    rec(ledger, usage=Usage(0, 0), ok=False)
    rec(ledger)
    (total,) = ledger.totals()
    assert (total.calls, total.failed_calls, total.prompt_tokens) == (2, 1, 100)


def test_costs_add_up_and_spent_reports_them(ledger):
    rec(ledger, "paidco", cost_usd=0.25)
    rec(ledger, "paidco", cost_usd=0.5)
    rec(ledger, "groq")
    assert ledger.spent("paidco") == 0.75
    assert ledger.spent("groq") == 0.0
    assert ledger.spent("unknown") == 0.0
    assert ledger.totals(provider="paidco")[0].cost_usd == 0.75


def test_day_is_the_utc_date(clock):
    zone = dt.timezone(dt.timedelta(hours=-6))
    clock.now = dt.datetime(2026, 11, 20, 22, 0, 0, tzinfo=zone)
    with UsageLedger(":memory:", clock=clock) as led:
        rec(led)
        assert led.totals()[0].day == "2026-11-21"


def test_default_clock_works():
    with UsageLedger(":memory:") as led:
        rec(led)
        assert led.totals()[0].calls == 1


def test_task_id_and_ok_are_stored(tmp_path):
    path = tmp_path / "usage.db"
    with UsageLedger(path) as led:
        rec(led, task_id="task-1")
        rec(led, ok=False, usage=Usage(0, 0))
    con = sqlite3.connect(path)
    rows = con.execute("SELECT provider, task_id, ok FROM usage ORDER BY id").fetchall()
    con.close()
    assert rows == [("groq", "task-1", 1), ("groq", None, 0)]


def test_ledger_persists_across_reopen(tmp_path):
    path = tmp_path / "usage.db"
    with UsageLedger(path) as first:
        rec(first)
    with UsageLedger(path) as second:
        rec(second)
        assert second.totals()[0].calls == 2


def test_database_refuses_update_and_delete(tmp_path):
    path = tmp_path / "usage.db"
    with UsageLedger(path) as led:
        rec(led)
    con = sqlite3.connect(path)
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("UPDATE usage SET provider = 'x'")
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("DELETE FROM usage")
    con.close()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"provider": ""},
        {"model": ""},
        {"role": ""},
        {"usage": Usage(-1, 0)},
        {"usage": Usage(0, -1)},
        {"cost_usd": -0.1},
    ],
)
def test_invalid_records_are_rejected_and_not_stored(ledger, kwargs):
    with pytest.raises(LedgerError):
        rec(ledger, **kwargs)
    assert ledger.totals() == []


def test_closed_ledger_refuses_work_and_close_is_idempotent():
    led = UsageLedger(":memory:")
    led.close()
    led.close()
    with pytest.raises(LedgerError):
        rec(led)
    with pytest.raises(LedgerError):
        led.totals()
    with pytest.raises(LedgerError):
        led.spent("groq")


def test_with_block_survives_an_explicit_close():
    with UsageLedger(":memory:") as led:
        led.close()
