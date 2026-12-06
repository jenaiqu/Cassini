"""Operational tables share the conversation file, never its event stream."""
import os
import sqlite3
import stat
import time
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from cassini.op_contracts import OperationError


def transient_contention(error: BaseException) -> bool:
    code = getattr(error, "sqlite_errorcode", 0)
    return isinstance(error, sqlite3.OperationalError) and (code & 0xff) in (
        sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED,
    )


DDL = (
    "CREATE TABLE op_meta(version INTEGER PRIMARY KEY,node TEXT NOT NULL)",
    """CREATE TABLE op_job(id TEXT PRIMARY KEY,owner TEXT NOT NULL,project TEXT NOT NULL,request TEXT NOT NULL,
       cap TEXT NOT NULL,args TEXT NOT NULL,binding TEXT NOT NULL,mode INTEGER NOT NULL,task_mode INTEGER NOT NULL,
       digest TEXT NOT NULL,state TEXT NOT NULL,result TEXT,created INTEGER NOT NULL,UNIQUE(owner,project,request))""",
    "CREATE INDEX op_queue ON op_job(owner,project,state,id)",
    "CREATE INDEX op_listing ON op_job(owner,project,id)",
    """CREATE TABLE op_grant(job TEXT PRIMARY KEY REFERENCES op_job(id),id TEXT UNIQUE NOT NULL,
       digest TEXT NOT NULL,issued INTEGER NOT NULL,expires INTEGER NOT NULL,used INTEGER,revoked INTEGER)""",
    """CREATE TABLE op_attempt(job TEXT PRIMARY KEY REFERENCES op_job(id),id TEXT UNIQUE NOT NULL,
       digest TEXT NOT NULL,grant_id TEXT,started INTEGER NOT NULL,finished INTEGER,disposition TEXT NOT NULL)""",
    """CREATE TABLE op_note(job TEXT UNIQUE NOT NULL REFERENCES op_job(id),id TEXT PRIMARY KEY,owner TEXT NOT NULL,
       project TEXT NOT NULL,text TEXT NOT NULL,created INTEGER NOT NULL)""",
    """CREATE TABLE op_audit(seq INTEGER PRIMARY KEY,job TEXT NOT NULL REFERENCES op_job(id),
       kind TEXT NOT NULL,at INTEGER NOT NULL)""",
    """CREATE TABLE op_plan(id TEXT PRIMARY KEY,owner TEXT NOT NULL,project TEXT NOT NULL,request TEXT NOT NULL,
       fingerprint TEXT NOT NULL,state TEXT NOT NULL,body TEXT,UNIQUE(owner,project,request))""",
    """CREATE TRIGGER op_note_authorized BEFORE INSERT ON op_note WHEN NOT EXISTS (
       SELECT 1 FROM op_job j JOIN op_grant g ON g.job=j.id AND g.digest=j.digest
       JOIN op_attempt a ON a.job=j.id AND a.digest=j.digest AND a.grant_id=g.id
       WHERE j.id=NEW.job AND j.state='running' AND j.cap='scratch.create_note'
       AND j.project=NEW.project AND j.owner=NEW.owner AND json_extract(j.args,'$.text')=NEW.text
       AND g.used IS NULL AND g.revoked IS NULL AND CAST(strftime('%s','now') AS INTEGER)>=g.issued AND CAST(strftime('%s','now') AS INTEGER)<g.expires
       AND a.disposition='started') BEGIN SELECT RAISE(ABORT,'unauthorized scratch creation'); END""",
    "CREATE INDEX op_history ON op_audit(job,seq)",
)


def _private_file(path: Path, *, optional: bool = False) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return optional
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077 and info.st_nlink == 1)


def private_store(path: Path) -> bool:
    if os.name != "posix":
        return False
    try:
        directory = path.parent.lstat()
        if directory.st_uid != os.geteuid() or directory.st_mode & 0o077:
            return False
        for parent in path.absolute().parents:
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.geteuid()):
                return False
            if info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX:
                return False
        return _private_file(path) and all(
            _private_file(path.with_name(path.name + suffix), optional=True)
            for suffix in ("-journal", "-wal", "-shm")
        )
    except OSError:
        return False


class JobStore:
    def __init__(self, path: Path):
        self.path = path
        with self.transaction(write=False) as db:
            state = self._schema(db)
        if state is None or state["version"] != 3:
            with self.transaction() as db:
                state = self._migrate(db)
        self.node = state["node"]

    @staticmethod
    def _schema(db):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='op_meta'").fetchone():
            return None
        rows = db.execute("SELECT version,node FROM op_meta LIMIT 2").fetchall()
        if len(rows) != 1 or rows[0]["version"] not in (1, 2, 3):
            raise OperationError("Unsupported operational schema.")
        return rows[0]

    def _migrate(self, db):
        state = self._schema(db)
        if state is None:
            for statement in DDL:
                db.execute(statement)
            for table in ("op_note", "op_audit"):
                for op in ("UPDATE", "DELETE"):
                    db.execute(f"CREATE TRIGGER {table}_{op} BEFORE {op} ON {table} "
                               "BEGIN SELECT RAISE(ABORT,'immutable record'); END")
            db.execute("INSERT INTO op_meta VALUES(1,?)", (uuid4().hex,))
            state = self._schema(db)
        if state["version"] == 1:
            db.execute("""CREATE TABLE op_link(plan TEXT NOT NULL REFERENCES op_plan(id),step TEXT NOT NULL,
                       job TEXT UNIQUE NOT NULL REFERENCES op_job(id),PRIMARY KEY(plan,step))""")
        if state["version"] < 3:
            db.execute("CREATE INDEX op_recent ON op_job(owner,project)")
            db.execute("CREATE INDEX op_recovery ON op_job(owner,project) WHERE "
                       "state IN ('running','recovery_required','interrupted')")
            db.execute("CREATE INDEX op_failures ON op_job(owner,project) WHERE state='failed'")
            db.execute("UPDATE op_meta SET version=3")
        return state

    @contextmanager
    def transaction(self, write: bool = True):
        with closing(sqlite3.connect(self.path, timeout=2)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db


def audit(db, job: str, kind: str) -> None:
    changed = db.execute("INSERT INTO op_audit(job,kind,at) VALUES(?,?,?)", (job, kind, int(time.time())))
    if changed.rowcount != 1:
        raise OperationError("Mandatory audit write failed.")


def scoped(db, job: str, owner: str, project: str):
    row = db.execute("SELECT * FROM op_job WHERE id=? AND owner=? AND project=?", (job, owner, project)).fetchone()
    if row is None:
        raise OperationError("Job unavailable in this scope.")
    return row


def transition(db, job: str, state: str) -> None:
    if db.execute("UPDATE op_job SET state=? WHERE id=?", (state, job)).rowcount != 1:
        raise OperationError("Job transition failed.")
    audit(db, job, state)
