import os
from pathlib import Path
from uuid import uuid4

import pytest

from cassini.op_contracts import OperationError
from cassini.op_planning import cancel_draft, describe, draft
from cassini.op_store import private_store
from cassini.runtime import Quasar


def test_cancelled_planning_receipt_discards_late_result(tmp_path, monkeypatch):
    request_id = uuid4().hex

    def late(ops, objective, scope, plan_id):
        with Quasar(tmp_path) as other:
            assert cancel_draft(other.operations, plan_id, project=scope)["state"] == "cancelled"
        return '{"v":1,"objective":"fixture","steps":[{"id":"s","cap":"math.multiply","version":1,' \
               '"args":{"a":2,"b":3},"after":[]}]}'

    monkeypatch.setattr("cassini.op_planning._generate", late)
    with Quasar(tmp_path) as runtime:
        ops = runtime.operations
        with pytest.raises(OperationError):
            draft(ops, request_id, "fixture", project="atlas", model=True)
        receipt = describe(ops, request_id, by_request=True, project="atlas")
        assert receipt["state"] == "cancelled" and receipt["plan"] is None
        assert not ops.records(project="atlas")
        with pytest.raises(OperationError):
            cancel_draft(ops, receipt["id"], project="other")


@pytest.mark.skipif(os.name != "posix", reason="POSIX private store checks")
def test_private_storage_checks_sidecars_and_missing_paths(tmp_path):
    db = tmp_path / "conversations.db"
    assert not private_store(db)
    db.touch(mode=0o600)
    assert private_store(db)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(db) + suffix)
        sidecar.touch()
        sidecar.chmod(0o644)
        assert not private_store(db)
        sidecar.chmod(0o600)
        assert private_store(db)
        sidecar.unlink()


@pytest.mark.skipif(os.name != "posix", reason="Scratch path requires POSIX privacy")
def test_approval_preview_expires_even_before_grant_is_issued(tmp_path, monkeypatch):
    times = iter((100, 400))
    monkeypatch.setattr("cassini.operations.time.monotonic", lambda: next(times))
    monkeypatch.setattr("cassini.operations.owner_consent", lambda _: True)
    with Quasar(tmp_path) as runtime:
        ops = runtime.operations
        key = ops.propose(uuid4().hex, "scratch.create_note", {"text":"fixture"})["id"]
        with pytest.raises(OperationError, match="preview expired"):
            ops.approve(key)
        assert ops.authorization(key)["grant"] is None
        assert ops.inspect(key)["state"] == "awaiting_approval"


def test_conversation_listing_validates_headers_with_one_select(tmp_path):
    with Quasar(tmp_path) as runtime:
        expected = [runtime._store.create("atlas" if i % 2 else None) for i in range(40)]
        statements = []
        db = runtime._store._log._connection()
        db.set_trace_callback(statements.append)
        try:
            assert runtime.conversations() == expected
        finally:
            db.set_trace_callback(None)
        assert len([sql for sql in statements if sql.strip().startswith("SELECT")]) == 1
