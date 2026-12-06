import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from cassini.background import Background, LEASE_SECONDS
from cassini.experiment import evaluate, register
from cassini.mission_records import inspect
from cassini.mission_work import generate
from cassini.op_contracts import OperationError
from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Existing standing grants require private POSIX storage")


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    clock = [10000]
    monkeypatch.setattr("cassini.background.time.time", lambda: clock[0])
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    monkeypatch.setattr("cassini.background.confirm_terminal", lambda *_: True)
    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        m = bg.missions
        key = m.create("atlas","Local experiment","Verified multiplication",
                       [{"cap":"math.multiply","args":{"a":6,"b":7}}])["id"]
        grant = m.authorize("atlas",key)["id"]
        root = generate(m,"atlas",key,grant,uuid4().hex)["id"]
        child = next(r["id"] for r in inspect(m,"atlas",key,"progress") if r["parent"] == root)
        yield bg,key,grant,child,clock


def test_opt_in_and_exclusive_start(prepared,tmp_path):
    bg,*_ = prepared
    assert not bg.status()["automatic"]
    with pytest.raises(OperationError):
        bg.start(automatic=True)
    bg.configure("enable")
    def start(_):
        with Quasar(tmp_path) as rt:
            try:
                return Background(rt.operations).start(automatic=True)
            except OperationError:
                return None
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(start,range(2)))
    fence, = (r for r in results if r)
    assert bg.tick(fence) is None
    bg.configure("stop")
    with pytest.raises(OperationError):
        bg.tick(fence)
    bg.configure("resume")
    bg.configure("disable")
    with pytest.raises(OperationError):
        bg.start(automatic=True)


def test_reclaim_queued_work_fences_old_worker_and_direct_claim(prepared,tmp_path):
    bg,key,grant,child,clock = prepared
    task = bg.enqueue("atlas",key,grant,child)
    fence = bg.start()
    _,job = bg._select(fence)
    with pytest.raises(OperationError,match="inactive"):
        bg.ops.run(job,project="atlas")
    clock[0] += LEASE_SECONDS+1
    with Quasar(tmp_path) as rt:
        other = Background(rt.operations)
        new = other.start()
        with pytest.raises(OperationError,match="inactive"):
            bg.ops.run(job,project="atlas",fence=fence)
        assert other.tick(new)["result"] == {"value":42}
        assert other.inspect("atlas",task)["state"] == "completed"
        assert other.tick(new) is None
        assert len(rt.operations.records(project="atlas",job=job,view="attempts")) == 1


@pytest.mark.parametrize("loss",["revoke","expire","cancel","pressure"])
def test_invalid_authority_and_pressure_produce_no_execution(prepared,monkeypatch,loss):
    bg,key,grant,child,clock = prepared
    task = bg.enqueue("atlas",key,grant,child)
    if loss == "revoke":
        bg.missions.revoke("atlas",key,grant)
    if loss == "expire":
        clock[0] += 31*86400
    if loss == "cancel":
        assert bg.cancel("atlas",task)["state"]=="cancelled"
    if loss == "pressure":
        monkeypatch.setattr("cassini.background.resource_ready",lambda _:False)
    assert bg.tick(bg.start()) is None
    assert not bg.ops.records(project="atlas")


def test_uncertain_attempt_is_not_replayed(prepared, monkeypatch):
    bg,key,grant,child,_ = prepared
    task = bg.enqueue("atlas",key,grant,child)
    old = bg.start()

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr("cassini.operations.finish",interrupt)
    with pytest.raises(KeyboardInterrupt):
        bg.tick(old)
    bg.release(old)
    assert bg.tick(bg.start()) is None
    assert bg.inspect("atlas",task)["state"] == "reconciliation_required"


def test_experiment_spec_is_data_and_verifies_existing_receipt(prepared):
    bg,key,grant,child,_ = prepared
    spec={"label":"Fixture","expected":42,"timeout_seconds":10}
    with pytest.raises(OperationError):
        register(bg,"atlas",key,grant,child,dict(spec,command="unapproved"))
    exp = register(bg,"atlas",key,grant,child,spec)
    assert register(bg,"atlas",key,grant,child,spec) == exp
    with pytest.raises(OperationError,match="verified"):
        evaluate(bg,"atlas",key,exp)
    bg.enqueue("atlas",key,grant,child)
    assert bg.tick(bg.start())["state"] == "completed"
    assert evaluate(bg,"atlas",key,exp)["state"] == "evaluated"
    with pytest.raises(OperationError):
        evaluate(bg,"elsewhere",key,exp)


def test_denied_or_failed_startup_approval_preserves_disabled_config(prepared,monkeypatch):
    import sqlite3

    bg,*_ = prepared
    monkeypatch.setattr("cassini.background.confirm_terminal",lambda *_:False)
    with pytest.raises(OperationError,match="declined"):
        bg.configure("enable")
    monkeypatch.setattr("cassini.background.confirm_terminal",lambda *_:True)
    with bg.ops.store.transaction() as db:
        db.execute("CREATE TRIGGER deny_enable BEFORE INSERT ON bg_audit WHEN NEW.event='enable' "
                   "BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):
        bg.configure("enable")
    assert not bg.status()["automatic"]


def test_maintenance_cursor_recovers_with_injected_audit_failure(tmp_path,monkeypatch):
    import sqlite3

    from cassini.background_maintenance import findings, scan

    monkeypatch.setattr("cassini.missions.confirm_terminal",lambda *_:True)
    with Quasar(tmp_path) as rt:
        service = Background(rt.operations)
        web = rt.knowledge
        claim = web.store.create("claim","Fixture question",project="atlas")
        args = [{"cap":"knowledge.evidence","args":{"entity":claim.id}}]
        key = service.missions.create("atlas","Inspect local evidence","Record gaps",args)["id"]
        grant = service.missions.authorize("atlas",key)["id"]
        with rt.operations.store.transaction() as db:
            db.execute("CREATE TRIGGER deny_scan BEFORE INSERT ON m5_event "
                       "WHEN NEW.kind='maintenance_inspected' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with pytest.raises(sqlite3.IntegrityError):
            scan(service,"atlas",key,grant)
        assert findings(service,"atlas",key) == []
        with rt.operations.store.transaction() as db:
            db.execute("DROP TRIGGER deny_scan")
    with Quasar(tmp_path) as rt:
        service = Background(rt.operations)
        assert scan(service,"atlas",key,grant)["inspected"]==1
        assert scan(service,"atlas",key,grant)["inspected"]==1
        finding, = findings(service,"atlas",key)
        assert finding["revision"]==1 and finding["entity"]==claim.id
        assert rt.knowledge.store.get(claim.id,project="atlas") == claim


def test_process_exit_between_link_and_claim_reclaims_same_job(prepared,tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    bg,key,grant,child,clock = prepared
    schedule = bg.enqueue("atlas",key,grant,child)
    script = """
import os, sys, time
from pathlib import Path
from cassini.runtime import Quasar
from cassini.background import Background
time.time = lambda: 10000
with Quasar(Path(sys.argv[1])) as rt:
    worker = Background(rt.operations)
    assert worker._select(worker.start())
    os._exit(43)
"""
    result = subprocess.run([sys.executable,"-c",script,str(tmp_path)],
                            cwd=Path(__file__).resolve().parents[1],timeout=10)
    assert result.returncode == 43
    job = bg.inspect("atlas",schedule)["job"]
    assert bg.ops.inspect(job,project="atlas")["state"] == "queued"
    clock[0] += LEASE_SECONDS+1
    assert bg.tick(bg.start())["id"] == job
    assert len(bg.ops.records(project="atlas",job=job,view="attempts")) == 1


def test_schedule_cancellation_after_link_blocks_claim(prepared):
    bg,key,grant,child,_ = prepared
    task = bg.enqueue("atlas",key,grant,child)
    fence = bg.start()
    _,job = bg._select(fence)
    assert bg.cancel("atlas",task)["state"] == "cancelled"
    with pytest.raises(OperationError):
        bg.ops.run(job,project="atlas",fence=fence)
    assert bg.ops.inspect(job,project="atlas")["state"] == "cancelled"
    assert not bg.ops.records(job=job,project="atlas",view="attempts")


def test_cancelled_experiment_cannot_be_evaluated(prepared):
    from cassini.experiment import cancel

    bg,key,grant,child,_ = prepared
    exp = register(bg,"atlas",key,grant,child,{"label":"Fixture","expected":42,"timeout_seconds":10})
    assert cancel(bg,"atlas",key,exp)["state"] == "cancelled"
    assert evaluate(bg,"atlas",key,exp)["result"] is None


def test_shared_runtime_interactive_lock_defers_background(prepared):
    import threading

    bg,key,grant,child,_ = prepared
    task = bg.enqueue("atlas",key,grant,child)
    fence = bg.start()
    entered = threading.Event()
    release = threading.Event()

    def interactive():
        with bg.ops.runtime._lock:
            entered.set()
            release.wait(5)

    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(interactive)
        try:
            assert entered.wait(5)
            assert bg.tick(fence) is None
            assert bg.inspect("atlas",task)["state"]=="ready"
        finally:
            release.set()
        worker.result(timeout=5)
    assert bg.tick(fence)["state"]=="completed"
