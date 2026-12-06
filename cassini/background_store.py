"""Durable background metadata in the M4/M5 transaction domain."""
import time

from cassini.knowledge_types import identifier
from cassini.op_contracts import OperationError

DDL = (
    "CREATE TABLE bg_schema(version INTEGER PRIMARY KEY CHECK(version=1))",
    """CREATE TABLE bg_control(owner TEXT PRIMARY KEY, automatic INTEGER NOT NULL DEFAULT 0,
       paused INTEGER NOT NULL DEFAULT 0, profile TEXT NOT NULL DEFAULT 'balanced',
       worker TEXT, epoch INTEGER NOT NULL DEFAULT 0, deadline INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE bg_schedule(id TEXT PRIMARY KEY,owner TEXT NOT NULL, project TEXT NOT NULL,
       mission TEXT NOT NULL REFERENCES m5_mission(id), objective TEXT NOT NULL REFERENCES m5_objective(id),
       grant_id TEXT NOT NULL REFERENCES m5_grant(id), state TEXT NOT NULL, due INTEGER NOT NULL,
       expires INTEGER NOT NULL, remaining INTEGER NOT NULL, job TEXT REFERENCES op_job(id), reason TEXT,
       UNIQUE(mission,objective))""",
    "CREATE INDEX bg_due ON bg_schedule(owner,state,due,id)",
    """CREATE TABLE bg_binding(job TEXT PRIMARY KEY REFERENCES op_job(id), schedule TEXT NOT NULL
       REFERENCES bg_schedule(id),worker TEXT NOT NULL,epoch INTEGER NOT NULL)""",
    """CREATE TABLE bg_audit(seq INTEGER PRIMARY KEY,owner TEXT NOT NULL,subject TEXT NOT NULL,
       event TEXT NOT NULL,at INTEGER NOT NULL)""",
    "CREATE INDEX bg_audit_scope ON bg_audit(owner,seq)",
)


def install(store, owner: str) -> None:
    with store.transaction() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_schema'").fetchone():
            for sql in DDL:
                db.execute(sql)
            db.execute("INSERT INTO bg_schema VALUES(1)")
        if [r[0] for r in db.execute("SELECT version FROM bg_schema LIMIT 2")] != [1]:
            raise OperationError("Unsupported background schema.")
        db.execute("INSERT OR IGNORE INTO bg_control(owner) VALUES(?)", (owner,))


def audit(db, owner: str, subject: str, event: str) -> None:
    if db.execute("INSERT INTO bg_audit(owner,subject,event,at) VALUES(?,?,?,?)",
                  (owner, subject, event, int(time.time()))).rowcount != 1:
        raise OperationError("Background audit write failed.")


def control(db, owner: str):
    return db.execute("SELECT * FROM bg_control WHERE owner=?", (owner,)).fetchone()


def schedule(db, owner: str, project: str, key: str):
    row = db.execute("SELECT * FROM bg_schedule WHERE owner=? AND project=? AND id=?",
                     (owner, project, identifier(key))).fetchone()
    if not row:
        raise OperationError("Background schedule unavailable.")
    return row


def check_fence(db, job: str, fence: tuple[str, int] | None) -> None:
    installed = db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_schema'").fetchone()
    if not installed:
        if fence:
            raise OperationError("Background job binding unavailable.")
        return
    row = db.execute("""SELECT b.worker,b.epoch,c.worker AS live_worker,c.epoch AS live_epoch,c.deadline,
                               c.paused,s.state,s.expires
                        FROM bg_binding b JOIN bg_schedule s ON s.id=b.schedule
                        JOIN bg_control c ON c.owner=s.owner WHERE b.job=?""", (job,)).fetchone()
    if row is None and fence is None:
        return
    now = int(time.time())
    if (not row or fence != (row["worker"], row["epoch"])
            or fence != (row["live_worker"], row["live_epoch"])
            or row["paused"] or row["state"] != "claimed" or now >= min(row["deadline"],row["expires"])):
        raise OperationError("Background worker or schedule is inactive.")
