"""End-to-end fixtures for the final M6 integration campaign."""
import os
import sqlite3
from uuid import uuid4

import pytest

from cassini.background import Background
from cassini.background_maintenance import configure, findings
from cassini.background_research import discover, inspect
from cassini.op_contracts import OperationError
from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Standing grants require verified private POSIX storage")


@pytest.fixture
def clock(monkeypatch):
    now = [10000]
    monkeypatch.setattr("cassini.background.time.time", lambda: now[0])
    monkeypatch.setattr("cassini.background.resource_ready", lambda _: True)
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    return now


def evidence_mission(bg, entity):
    scope = [{"cap": "knowledge.evidence", "args": {"entity": entity}}]
    mission = bg.missions.create("atlas", "Research fixture", "Inspect current evidence", scope)["id"]
    return mission, bg.missions.authorize("atlas", mission)["id"]


def test_discovery_report_across_verified_receipt_and_restart(tmp_path, clock):
    request = uuid4().hex
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        web = runtime.knowledge
        claim = web.store.create("claim", "Unverified finding", project="atlas")
        web.store.create("claim", "Outside scope", project="atlas")
        key, grant = evidence_mission(bg, claim.id)
        planned = discover(bg, "atlas", key, grant, request)
        assert planned["source"]["entity"] == claim.id
        session = planned["session"]
        assert discover(bg, "atlas", key, grant, request)["session"] == session
        fence = bg.start()
        receipt = bg.tick(fence)
        assert receipt["result"]["entity"] == claim.id
        assert inspect(bg, "atlas", session)["checkpoint"] == []
        bg.release(fence)
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        fence = bg.start()
        assert bg.tick(fence) is None
        state = inspect(bg, "atlas", session)
        assert state["state"] == "completed"
        assert state["report"]["claim_verification"] == "not_established"
        finding, = state["report"]["findings"]
        assert finding["job"] == receipt["id"]
        assert finding["observation"] == dict(entity=claim.id, revision=1, recorded_references=0)
        bg.missions.revoke("atlas", key, grant)
        with pytest.raises(OperationError, match="inactive"):
            discover(bg, "atlas", key, grant, uuid4().hex)
        assert len(runtime.operations.records(project="atlas")) == 1


def test_research_audit_failure_rolls_back_objective_discovery(tmp_path, clock):
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        claim = runtime.knowledge.store.create("claim", "Unverified finding", project="atlas")
        key, grant = evidence_mission(bg, claim.id)
        request = uuid4().hex
        with bg.ops.store.transaction() as db:
            db.execute("CREATE TRIGGER deny_research BEFORE INSERT ON bg_audit "
                       "WHEN NEW.event='research_started' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with pytest.raises(sqlite3.IntegrityError):
            discover(bg, "atlas", key, grant, request)
        with bg.ops.store.transaction() as db:
            assert db.execute("SELECT count(*) FROM m5_objective").fetchone()[0] == 0
            db.execute("DROP TRIGGER deny_research")
        assert not discover(bg, "atlas", key, grant, request)["replay"]


def test_recurring_maintenance_reports_candidates_and_revision_drift(tmp_path, clock):
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        web = runtime.knowledge
        a, b, c = [web.store.create("claim", text, project="atlas") for text in ("First", "Second", "Third")]
        web.link(a.id, "contradicts", b.id, project="atlas", candidate=True)
        web.link(a.id, "related_to", c.id, project="atlas")
        web.store.revise(c.id, "New edition", project="atlas", expected_revision=1, reason="Fixture revision")
        key, grant = evidence_mission(bg, a.id)
        configure(bg, "atlas", key, grant, enabled=True)
        assert bg.tick(bg.start()) is None
        row, = findings(bg, "atlas", key)
        assert row["contradiction_candidates"] == row["stale_relationships"] == 1
        assert web.store.get(a.id, project="atlas") == a


def test_maintenance_contention_budget_persists_across_restart(tmp_path, clock, monkeypatch):
    from cassini import background_maintenance

    real_scan = background_maintenance._scan
    calls = []

    def fail_after_scan(*args):
        calls.append(clock[0])
        real_scan(*args)
        error = sqlite3.OperationalError("fixture")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise error

    monkeypatch.setattr(background_maintenance, "_scan", fail_after_scan)
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        a = runtime.knowledge.store.create("claim", "Pending check", project="atlas")
        key, grant = evidence_mission(bg, a.id)
        configure(bg, "atlas", key, grant, enabled=True)
        fence = bg.start()
        bg.tick(fence)
        assert findings(bg, "atlas", key) == []
        bg.release(fence)
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        fence = bg.start()
        for now in (10004, 10005, 10014, 10015, 10050):
            clock[0] = now
            bg.tick(fence)
        assert calls == [10000, 10005, 10015]
        assert findings(bg, "atlas", key) == []
        with bg.ops.store.transaction(False) as db:
            assert db.execute("SELECT enabled,remaining FROM bg_maintenance").fetchone()[:] == (0, 0)
            assert db.execute("SELECT event FROM bg_audit WHERE subject=? ORDER BY seq DESC",
                              (key,)).fetchone()[0] == "maintenance_recovery_exhausted"


def test_telemetry_that_ages_during_writer_wait_defers_admission(tmp_path, clock, monkeypatch):
    import time

    wall = [100]
    monkeypatch.setattr(time, "monotonic", lambda: wall[0])

    def ready(_path):
        wall[0] += 6
        return True

    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        claim = runtime.knowledge.store.create("claim", "Evidence to check", project="atlas")
        key, grant = evidence_mission(bg, claim.id)
        report = discover(bg, "atlas", key, grant, uuid4().hex)
        fence = bg.start()
        with monkeypatch.context() as patch:
            patch.setattr("cassini.background.resource_ready", ready)
            assert bg.tick(fence) is None
        assert runtime.operations.records(project="atlas") == []
        assert bg.tick(fence)["state"] == "completed"
        bg.tick(fence)
        assert inspect(bg, "atlas", report["session"])["state"] == "completed"
