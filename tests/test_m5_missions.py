import os
import sqlite3
import threading
from contextlib import closing
from uuid import uuid4

import pytest

from cassini.mission_records import checkpoint, inspect, retain
from cassini.mission_work import add_dependency, advance, cancel, generate, revise
from cassini.missions import DAY, Missions
from cassini.op_contracts import OperationError
from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Production owner consent requires private POSIX storage")
MATH = {"cap":"math.multiply","args":{"a":6,"b":7}}


@pytest.fixture
def subject(tmp_path, monkeypatch):
    clock = [10000]
    monkeypatch.setattr("cassini.missions.time.time", lambda: clock[0])
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    with Quasar(tmp_path) as runtime:
        yield runtime, Missions(runtime.operations), clock


def arrange(context):
    runtime, service, clock = context
    claim = runtime.knowledge.store.create("claim","Local fixture",project="atlas")
    evidence = {"cap":"knowledge.evidence","args":{"entity":claim.id}}
    key = service.create("atlas","Verify fixture","Keep two verified receipts",[MATH,evidence])["id"]
    grant = service.authorize("atlas", key)
    assert grant["expires"] == clock[0]+30*DAY
    root = generate(service,"atlas",key,grant["id"],uuid4().hex)["id"]
    children = [row["id"] for row in inspect(service,"atlas",key,"progress") if row["parent"] == root]
    return key, grant["id"], root, children, claim


def test_supervised_demo_resume_and_research(subject, tmp_path):
    _, service, clock = subject
    key, grant, root, (first, second), claim = arrange(subject)
    with pytest.raises(OperationError, match="blocked"):
        advance(service,"atlas",key,grant,second)
    with pytest.raises(OperationError, match="cycle"):
        add_dependency(service,"atlas",key,first,second)
    assert advance(service,"atlas",key,grant,first)["result"] == {"value":42}
    assert advance(service,"atlas",key,grant,first)["result"] == {"value":42}
    retain(service,"atlas",key,second,"uncertainty","Calibration remains unresolved",
           [{"id":claim.id,"revision":claim.revision}])
    saved = checkpoint(service,"atlas",key)
    clock[0] += 1
    with Quasar(tmp_path) as reopened:
        resumed = Missions(reopened.operations)
        assert inspect(resumed,"atlas",key,"restore",saved)["objectives"][1]["state"] == "verified"
        assert inspect(resumed,"atlas",key,"research")[0]["kind"] == "uncertainty"
        assert advance(resumed,"atlas",key,grant,second)["state"] == "completed"
        states = {o["id"]:o["state"] for o in inspect(resumed,"atlas",key,"progress")}
        assert states[root] == "verified"
        assert not reopened._ledger.totals()
        assert not reopened.conversations()


def test_decline_renew_cancel_and_wrong_scope(subject, monkeypatch):
    _, service, clock = subject
    key, grant, root, (first, second), _ = arrange(subject)
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: False)
    with pytest.raises(OperationError, match="declined"):
        service.authorize("atlas",key,renew=grant)
    with pytest.raises(OperationError):
        service.inspect("elsewhere",key)
    clock[0] += 30*DAY
    with pytest.raises(OperationError, match="inactive"):
        advance(service,"atlas",key,grant,first)
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    fresh = service.authorize("atlas",key,renew=grant,days=1)
    assert fresh["expires"] == clock[0]+DAY
    assert revise(service,"atlas",key,first,1,MATH,"retain an explicit replan") == 2
    cancel(service,"atlas",key,root)
    with pytest.raises(OperationError):
        advance(service,"atlas",key,fresh["id"],second)
    assert [e["kind"] for e in inspect(service,"atlas",key,"audit")][:2] == ["objective_cancelled","plan_revised"]


def test_revocation_after_claim_blocks_m4_executor(subject, monkeypatch):
    from cassini.op_execution import finish

    runtime, service, _ = subject
    key, grant, _, (first, _), _ = arrange(subject)
    def revoke_then_finish(ops, job, project, attempt):
        service.revoke(project,key,grant)
        finish(ops,job,project,attempt)
    monkeypatch.setattr("cassini.operations.finish", revoke_then_finish)
    with pytest.raises(OperationError, match="Attempt failed"):
        advance(service,"atlas",key,grant,first)
    job = inspect(service,"atlas",key,"progress")[1]["job"]
    assert runtime.operations.inspect(job,project="atlas")["state"] == "failed"


def test_concurrent_revocation_before_claim_and_restore_binding(subject, tmp_path, monkeypatch):
    runtime, service, _ = subject
    key, grant, _, (first, _), _ = arrange(subject)
    target = tmp_path / "restore"
    target.mkdir(mode=0o700)
    dest = target / "conversations.db"
    dest.touch(mode=0o600)
    with closing(sqlite3.connect(runtime.operations.store.path)) as source, closing(sqlite3.connect(dest)) as copy:
        source.backup(copy)
        assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with Quasar(target) as restored:
        with pytest.raises(OperationError, match="another storage"):
            generate(Missions(restored.operations),"atlas",key,grant,uuid4().hex)
    original_run = runtime.operations.run
    def revoke_then_claim(job, *, project):
        def revoke():
            with Quasar(tmp_path) as other:
                Missions(other.operations).revoke(project,key,grant)
        worker = threading.Thread(target=revoke)
        worker.start()
        worker.join(5)
        assert not worker.is_alive()
        return original_run(job,project=project)
    monkeypatch.setattr(runtime.operations,"run",revoke_then_claim)
    with pytest.raises(OperationError, match="inactive"):
        advance(service,"atlas",key,grant,first)
    job = inspect(service,"atlas",key,"progress")[1]["job"]
    assert runtime.operations.records(job=job,project="atlas",view="attempts") == []


def test_model_draft_can_propose_only_scoped_operations(subject):
    import json

    from cassini.op_planning import draft

    runtime, service, _ = subject
    key = service.create("atlas","Check multiplication","Verified receipt",[MATH])["id"]
    grant = service.authorize("atlas",key)["id"]
    for operand in (9,6):
        proposal = {"v":1,"objective":"fixture","steps":[{"id":"s","cap":"math.multiply",
                    "version":1,"args":{"a":operand,"b":7},"after":[]}]}
        plan_id = draft(runtime.operations,uuid4().hex,json.dumps(proposal),project="atlas")["id"]
        if operand == 9:
            with pytest.raises(OperationError,match="approved workload"):
                generate(service,"atlas",key,grant,uuid4().hex,plan_id)
        else:
            root = generate(service,"atlas",key,grant,uuid4().hex,plan_id)["id"]
            assert advance(service,"atlas",key,grant,root)["result"] == {"value":42}


def test_mission_schema_migrates_without_reinterpreting_legacy_objectives(subject):
    runtime, service, _ = subject
    key, grant, _, _, _ = arrange(subject)
    with runtime.operations.store.transaction() as db:
        db.execute("ALTER TABLE m5_objective DROP COLUMN initial_grant")
        db.execute("DROP TABLE m5_meta")
        db.execute("CREATE TABLE m5_meta(version INTEGER PRIMARY KEY CHECK(version=1))")
        db.execute("INSERT INTO m5_meta VALUES(1)")
    reopened = Missions(runtime.operations)
    assert len(inspect(reopened,"atlas",key,"progress")) == 3
    assert inspect(reopened,"atlas",key,"grants")[0]["id"] == grant
    with runtime.operations.store.transaction(False) as db:
        assert db.execute("SELECT version FROM m5_meta").fetchone()[0] == 2
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_failed_admission_audit_rolls_back_link_job_and_attempt(subject):
    runtime, service, _ = subject
    key, grant, _, (first, _), _ = arrange(subject)
    with runtime.operations.store.transaction() as db:
        db.execute("CREATE TRIGGER deny_mission_audit BEFORE INSERT ON m5_event "
                   "WHEN NEW.kind='job_admitted' BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):
        advance(service,"atlas",key,grant,first)
    with runtime.operations.store.transaction(False) as db:
        for table in ("m5_job","op_job","op_attempt"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_limited_graph_rejects_duplicate_workload_under_new_request(subject):
    runtime, service, _ = subject
    key, grant, _, _, _ = arrange(subject)
    with pytest.raises(OperationError, match="already has"):
        generate(service,"atlas",key,grant,uuid4().hex)
    assert len(inspect(service,"atlas",key,"progress")) == 3
    assert not runtime._ledger.totals()
