import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from cassini.knowledge_types import KnowledgeError
from cassini.op_contracts import OperationError
from cassini.runtime import Quasar


@pytest.mark.skipif(os.name != "posix", reason="Real private scratch storage requires POSIX owner verification")
@pytest.mark.parametrize("boundary", ["claim", "insert", "completion"])
def test_process_death_leaves_verified_or_provably_absent_effect(tmp_path, monkeypatch, boundary):
    monkeypatch.setattr("cassini.operations.owner_consent", lambda _: True)
    with Quasar(tmp_path) as rt:
        ops = rt.operations
        job = ops.propose(uuid4().hex, "scratch.create_note", {"text": "crash fixture"})["id"]
        ops.approve(job)
    fixture = """
import os,sys
from pathlib import Path
from cassini.runtime import Quasar
import cassini.operations as operations
import cassini.op_execution as execution
def crash(*args): os._exit(37)
with Quasar(Path(sys.argv[1])) as rt:
    if sys.argv[3] == "claim": operations.finish = crash
    if sys.argv[3] == "insert": execution.transition = crash
    rt.operations.run(sys.argv[2])
    crash()
"""
    result = subprocess.run([sys.executable, "-c", fixture, str(tmp_path), job, boundary],
                            cwd=Path(__file__).resolve().parents[1], timeout=15)
    assert result.returncode == 37
    with Quasar(tmp_path) as rt:
        ops = rt.operations
        before = ops.inspect(job)
        assert before["state"] == ("completed" if boundary == "completion" else "running")
        final = ops.stop(job, recovery=True)
        assert final["state"] == ("completed" if boundary == "completion" else "interrupted")
        with ops.store.transaction(False) as db:
            assert db.execute("SELECT count(*) FROM op_note").fetchone()[0] == int(boundary == "completion")
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        if boundary != "completion":
            with pytest.raises(OperationError):
                ops.run(job)


def test_migration_rollback_and_unchanged_conversation_count(tmp_path):
    with Quasar(tmp_path) as rt:
        assert rt.status()["conversations"] == 0
        with sqlite3.connect(tmp_path / "conversations.db") as db:
            db.execute("CREATE TABLE op_link(conflict INTEGER)")
        with pytest.raises(sqlite3.DatabaseError):
            rt.operations
        with sqlite3.connect(tmp_path / "conversations.db") as db:
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='op_meta'").fetchone()
            db.execute("DROP TABLE op_link")
        ops = rt.operations
        with ops.store.transaction() as db:
            db.execute("UPDATE op_meta SET version=999")
    with Quasar(tmp_path) as rt:
        with pytest.raises(OperationError):
            rt.operations
        assert rt.conversations() == []


def test_evidence_binding_scope_and_explicit_learning(tmp_path):
    with Quasar(tmp_path) as rt:
        ops, web = rt.operations, rt.knowledge
        a = web.store.create("claim","Gauge test",project="a")
        args = {"entity":a.id}
        with pytest.raises(KnowledgeError):
            ops.propose(uuid4().hex,"knowledge.evidence",args,project="b")
        job = ops.propose(uuid4().hex,"knowledge.evidence",args,project="a")["id"]
        ops.submit(job,project="a")
        assert ops.run(job,project="a")["result"]["references"] == []
        assert not rt.learning.pending(project="a")
        p = ops.propose_learning(job,project="a")
        assert ops.propose_learning(job,project="a") == p
        assert rt.learning.inspect(p["proposals"][0],project="a").state == "pending"
        stale = ops.propose(uuid4().hex,"knowledge.evidence",args,project="a")["id"]
        web.store.revise(a.id,"Corrected gauge",project="a",expected_revision=1,reason="new log")
        with pytest.raises(OperationError):
            ops.submit(stale,project="a")


def test_no_direct_note_insert_unknown_effect_and_no_secret_in_audit(tmp_path):
    with Quasar(tmp_path) as rt:
        ops = rt.operations
        with pytest.raises(KnowledgeError):
            ops.propose(uuid4().hex, "scratch.create_note", {"text":"sk-"+"a"*32})
        assert ops.records() == []
        job = ops.propose(uuid4().hex,"math.multiply",{"a":2,"b":3})["id"]
        with ops.store.transaction() as db, pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO op_note VALUES(?,?,?,?,?,?)",(job,uuid4().hex,ops.owner,"","invalid",1))
        with ops.store.transaction() as db:
            db.execute("UPDATE op_job SET cap='unknown',state='running' WHERE id=?",(job,))
        assert ops.stop(job,recovery=True)["state"]=="recovery_required"
        with pytest.raises(OperationError):
            ops.run(job)


def test_rejected_admission_and_verified_sqlite_restore(tmp_path):
    with Quasar(tmp_path/"source") as rt:
        ops = rt.operations
        key = uuid4().hex
        with ops.store.transaction() as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON op_audit BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with pytest.raises(sqlite3.Error):
            ops.propose(key,"math.multiply",{"a":5,"b":6})
        assert not ops.records()
        with ops.store.transaction() as db:
            db.execute("DROP TRIGGER fail")
        job = ops.propose(key,"math.multiply",{"a":5,"b":6})["id"]
        ops.submit(job)
        ops.run(job)
    restore = tmp_path/"restore"
    restore.mkdir(mode=0o700)
    for name in ("conversations.db","brain.db","usage.db"):
        with sqlite3.connect(tmp_path/"source"/name) as src, sqlite3.connect(restore/name) as dest:
            src.backup(dest)
            assert dest.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        (restore/name).chmod(0o600)
    with Quasar(restore) as rt:
        assert rt.operations.inspect(job)["result"]=={"value":30}
        assert rt.operations.records(job=job,view="audit")[0]["kind"]=="completed"
