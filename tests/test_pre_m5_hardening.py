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


def test_plan_link_failure_rolls_back_job_admission(tmp_path):
    import sqlite3

    from cassini.op_planning import stage

    body = ('{"v":1,"objective":"fixture","steps":[{"id":"s","cap":"math.multiply","version":1,'
            '"args":{"a":2,"b":3},"after":[]}]}')
    with Quasar(tmp_path) as runtime:
        ops = runtime.operations
        plan_id = draft(ops, uuid4().hex, body)["id"]
        with ops.store.transaction() as db:
            db.execute("CREATE TRIGGER skip_link BEFORE INSERT ON op_link BEGIN SELECT RAISE(IGNORE); END")
        with pytest.raises(OperationError, match="linkage"):
            stage(ops, plan_id, "s")
        assert ops.records() == []
        with ops.store.transaction() as db:
            assert not db.execute("SELECT 1 FROM op_audit").fetchone()
            db.execute("DROP TRIGGER skip_link")
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert stage(ops, plan_id, "s") == stage(ops, plan_id, "s")
        assert len(ops.records()) == 1
        with sqlite3.connect(ops.store.path) as lock:
            lock.execute("BEGIN IMMEDIATE")
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                stage(ops, plan_id, "s")
        assert len(ops.records()) == 1


def test_ranked_candidates_match_unoptimized_sql_with_scope_and_visibility(tmp_path):
    from cassini.knowledge_query import KnowledgeQuery
    from cassini.knowledge_schema import CURRENT

    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        for i in range(24):
            item = web.store.create("claim", f"Quartz {'calibration ' * (i % 4)}fixture {i}",
                                    project="atlas" if i % 3 else "elsewhere",
                                    visibility="private" if i % 5 else "reference")
            if i % 7 == 0:
                web.store.revise(item.id, item.text, project=item.project, lifecycle="retracted",
                                 expected_revision=1, reason="fixture")
        for provider_context in (False, True):
            extra = " AND e.visibility!='private'" if provider_context else ""
            with web.store.transaction(write=False) as db:
                rows = db.execute(CURRENT + " JOIN kw_fts ON kw_fts.rowid=e.rowid"
                                  " WHERE e.project=? AND r.lifecycle='current' AND kw_fts MATCH ?" +
                                  extra + " ORDER BY bm25(kw_fts),e.id LIMIT 8", ("atlas", '"quartz" OR "fixture"'))
                expected = [web.store.entity(row) for row in rows]
            query = KnowledgeQuery("quartz fixture", "atlas", limit=8)
            assert web.search(query, for_context=provider_context) == expected


def test_open_initialized_job_store_does_not_need_writer_lock(tmp_path):
    import sqlite3

    from cassini.op_store import JobStore

    with Quasar(tmp_path) as runtime:
        ops = runtime.operations
        job = ops.propose(uuid4().hex, "math.multiply", {"a":2,"b":3})["id"]
        with sqlite3.connect(ops.store.path) as writer:
            writer.execute("BEGIN IMMEDIATE")
            reopened = JobStore(ops.store.path)
            assert reopened.node == ops.store.node
            with reopened.transaction(write=False) as reader:
                assert reader.execute("SELECT state FROM op_job WHERE id=?", (job,)).fetchone()[0] == "proposed"
