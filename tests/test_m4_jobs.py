import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from cassini.op_contracts import OperationError
from cassini.runtime import Quasar


@pytest.fixture
def owner(tmp_path, monkeypatch):
    # This fixture replaces only foreground human input, exclusively in pytest.
    monkeypatch.setattr("cassini.operations.owner_consent", lambda action: True)
    if os.name != "posix":
        # Isolate the state-machine fixtures from the independently gated platform adapter.
        monkeypatch.setattr("cassini.op_execution.private_store", lambda path: path.parent == tmp_path / "private")
    with Quasar(tmp_path / "private") as rt:
        yield rt


def note(ops, request=None, project="atlas"):
    return ops.propose(request or uuid4().hex, "scratch.create_note", {"text": "private calibration"},
                       project=project)["id"]


def test_exact_approval_and_private_replay(owner):
    ops = owner.operations
    key = uuid4().hex
    job = note(ops, key)
    assert note(ops, key) == job
    for fn in (ops.run, ops.submit):
        with pytest.raises(OperationError):
            fn(job, project="atlas")
    with pytest.raises(OperationError):
        ops.propose(key, "scratch.create_note", {"text": "other"}, project="atlas")
    with pytest.raises(OperationError):
        ops.approve(job, project="other")
    ops.approve(job, project="atlas")
    with pytest.raises(OperationError):
        ops.approve(job, project="atlas")
    done = ops.run(job, project="atlas")
    assert done["state"] == "completed" and ops.run(job, project="atlas")==done
    assert "private calibration" not in str(ops.records(project="atlas", job=job, view="audit"))
    assert not owner.conversations()
    with ops.store.transaction(False) as db:
        assert db.execute("SELECT count(*) FROM op_note").fetchone()[0] == 1
        assert db.execute("SELECT used FROM op_grant").fetchone()[0]
    with pytest.raises(OperationError):
        ops.inspect(job, project="other", preview=True)


@pytest.mark.parametrize("fault", ["op_note", "verify", "completed", "approved", "expired", "changed"])
def test_faults_never_commit_a_partial_write(owner, fault):
    ops = owner.operations
    job = note(ops)
    with ops.store.transaction() as db:
        if fault == "approved":
            db.execute("CREATE TRIGGER fault BEFORE INSERT ON op_grant BEGIN SELECT RAISE(ABORT,'fixture'); END")
    if fault == "approved":
        with pytest.raises(sqlite3.Error):
            ops.approve(job, project="atlas")
    else:
        ops.approve(job, project="atlas")
        with ops.store.transaction() as db:
            if fault == "op_note":
                db.execute("CREATE TRIGGER fault BEFORE INSERT ON op_note BEGIN SELECT RAISE(ABORT,'fixture'); END")
            elif fault == "verify":
                db.execute("CREATE TRIGGER fault BEFORE INSERT ON op_note BEGIN SELECT RAISE(IGNORE); END")
            elif fault == "completed":
                db.execute("CREATE TRIGGER fault BEFORE INSERT ON op_audit WHEN NEW.kind='completed' "
                           "BEGIN SELECT RAISE(ABORT,'fixture'); END")
            elif fault == "expired":
                db.execute("UPDATE op_grant SET expires=0")
            else:
                db.execute("""UPDATE op_job SET args='{"text":"changed"}'""")
        with pytest.raises(OperationError):
            ops.run(job, project="atlas")
    with ops.store.transaction(False) as db:
        assert not db.execute("SELECT * FROM op_note").fetchall()
        assert not db.execute("SELECT used FROM op_grant WHERE used IS NOT NULL").fetchall()


def test_concurrent_idempotency_and_status_after_restart(owner):
    ops, key = owner.operations, uuid4().hex
    path = ops.store.path.parent
    def worker(_):
        with Quasar(path) as rt:
            return note(rt.operations, key)
    with ThreadPoolExecutor(2) as pool:
        a,b = pool.map(worker, range(2))
    assert a == b
    ops.approve(a, project="atlas")
    def run(_):
        with Quasar(path) as rt:
            try:
                return rt.operations.run(a, project="atlas")["state"]
            except OperationError:
                return "in_progress"
    with ThreadPoolExecutor(2) as pool:
        assert "completed" in pool.map(run, range(2))
    with Quasar(path) as rt:
        assert rt.operations.stop(a, project="atlas")["state"] == "completed"
        assert len(rt.operations.records(job=a, project="atlas", view="attempts")) == 1


def test_owner_rejection_and_cancelled_grant(owner, monkeypatch):
    ops = owner.operations
    job = note(ops)
    monkeypatch.setattr("cassini.operations.owner_consent", lambda _: False)
    assert ops.approve(job, project="atlas")["state"] == "cancelled"
    with pytest.raises(OperationError):
        ops.run(job, project="atlas")


def test_ignored_completion_audit_rolls_back_note_and_grant(owner):
    ops = owner.operations
    job = note(ops)
    ops.approve(job, project="atlas")
    with ops.store.transaction() as db:
        db.execute("CREATE TRIGGER ignore_audit BEFORE INSERT ON op_audit WHEN NEW.kind='completed' "
                   "BEGIN SELECT RAISE(IGNORE); END")
    with pytest.raises(OperationError):
        ops.run(job, project="atlas")
    assert ops.inspect(job, project="atlas")["state"] == "failed"
    grant = ops.authorization(job, project="atlas")["grant"]
    assert grant["used"] is None and grant["revoked"]
    with ops.store.transaction(False) as db:
        assert db.execute("SELECT count(*) FROM op_note").fetchone()[0] == 0


def test_cancel_before_finish_prevents_a_claimed_write(owner, monkeypatch):
    from cassini.op_execution import finish

    ops = owner.operations
    job = note(ops)
    ops.approve(job, project="atlas")

    def cancel_then_finish(service, job_id, project, attempt):
        with Quasar(service.store.path.parent) as other:
            assert other.operations.stop(job_id, project=project)["state"] == "cancelled"
        finish(service, job_id, project, attempt)

    monkeypatch.setattr("cassini.operations.finish", cancel_then_finish)
    with pytest.raises(OperationError):
        ops.run(job, project="atlas")
    assert ops.inspect(job, project="atlas")["state"] == "cancelled"
    assert ops.records(job=job, project="atlas", view="attempts")[0]["disposition"] == "no_effect"
