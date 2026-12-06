"""Additive mission tables in the operational transaction domain."""
import time
from pathlib import Path
from uuid import uuid4

from cassini.knowledge_types import identifier, read_json
from cassini.op_contracts import OperationError
from cassini.op_store import private_store

DDL = (
    "CREATE TABLE m5_meta(version INTEGER PRIMARY KEY CHECK(version=2))",
    """CREATE TABLE m5_mission(id TEXT PRIMARY KEY,owner TEXT NOT NULL,project TEXT NOT NULL,
       node TEXT NOT NULL,purpose TEXT NOT NULL,criteria TEXT NOT NULL,scope TEXT NOT NULL,
       state TEXT NOT NULL,created INTEGER NOT NULL)""",
    "CREATE INDEX m5_projects ON m5_mission(owner,project,id)",
    """CREATE TABLE m5_grant(id TEXT PRIMARY KEY,mission TEXT NOT NULL REFERENCES m5_mission(id),
       issued INTEGER NOT NULL,expires INTEGER NOT NULL,revoked INTEGER,previous TEXT REFERENCES m5_grant(id),
       binding TEXT NOT NULL,storage TEXT NOT NULL)""",
    """CREATE TABLE m5_objective(id TEXT PRIMARY KEY,mission TEXT NOT NULL REFERENCES m5_mission(id),
       parent TEXT REFERENCES m5_objective(id),initial_grant TEXT NOT NULL REFERENCES m5_grant(id),
       request TEXT NOT NULL,ordinal INTEGER NOT NULL,
       rationale TEXT NOT NULL,created INTEGER NOT NULL,cancelled INTEGER,UNIQUE(mission,request,ordinal))""",
    """CREATE TABLE m5_revision(objective TEXT NOT NULL REFERENCES m5_objective(id),version INTEGER NOT NULL,
       item TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(objective,version))""",
    """CREATE TABLE m5_dependency(objective TEXT NOT NULL REFERENCES m5_objective(id),
       prerequisite TEXT NOT NULL REFERENCES m5_objective(id),PRIMARY KEY(objective,prerequisite))""",
    """CREATE TABLE m5_job(job TEXT PRIMARY KEY REFERENCES op_job(id),objective TEXT NOT NULL,
       version INTEGER NOT NULL,grant_id TEXT NOT NULL REFERENCES m5_grant(id),
       FOREIGN KEY(objective,version) REFERENCES m5_revision(objective,version),
       UNIQUE(objective,version))""",
    """CREATE TABLE m5_event(seq INTEGER PRIMARY KEY,mission TEXT NOT NULL REFERENCES m5_mission(id),
       kind TEXT NOT NULL,subject TEXT NOT NULL,at INTEGER NOT NULL)""",
    "CREATE INDEX m5_events ON m5_event(mission,seq)",
    """CREATE TABLE m5_checkpoint(id TEXT PRIMARY KEY,mission TEXT NOT NULL REFERENCES m5_mission(id),
       snapshot TEXT NOT NULL,at INTEGER NOT NULL)""",
    """CREATE TABLE m5_research(id TEXT PRIMARY KEY,mission TEXT NOT NULL REFERENCES m5_mission(id),
       objective TEXT NOT NULL REFERENCES m5_objective(id),kind TEXT NOT NULL,body TEXT NOT NULL,
       evidence TEXT NOT NULL,at INTEGER NOT NULL)""",
)


EXTENSION_DDL = (
    """CREATE TABLE m5_extension(version INTEGER PRIMARY KEY CHECK(version=1))""",
    """CREATE TABLE m5_basis(objective TEXT NOT NULL,version INTEGER NOT NULL,
       snapshot TEXT NOT NULL, PRIMARY KEY(objective,version),
       FOREIGN KEY(objective,version) REFERENCES m5_revision(objective,version))""",
    """CREATE TABLE m5_decision(seq INTEGER PRIMARY KEY,id TEXT UNIQUE NOT NULL,node TEXT NOT NULL,
       owner TEXT NOT NULL,project TEXT NOT NULL,statement TEXT NOT NULL,rationale TEXT NOT NULL,
       sources TEXT NOT NULL,previous TEXT UNIQUE REFERENCES m5_decision(id),
       approved INTEGER NOT NULL,binding TEXT NOT NULL)""",
    "CREATE INDEX m5_decision_scope ON m5_decision(node,owner,project,seq)",
    """CREATE TRIGGER m5_decision_immutable BEFORE UPDATE ON m5_decision
       BEGIN SELECT RAISE(ABORT, 'decision history is immutable'); END""",
    """CREATE TRIGGER m5_decision_retained BEFORE DELETE ON m5_decision
       BEGIN SELECT RAISE(ABORT, 'decision history is immutable'); END""",
)


def extension(db) -> None:
    found = db.execute("SELECT 1 FROM sqlite_master WHERE name='m5_extension'").fetchone()
    if not found:
        for statement in EXTENSION_DDL:
            db.execute(statement)
        db.execute("INSERT INTO m5_extension VALUES(1)")
    elif [row[0] for row in db.execute("SELECT version FROM m5_extension LIMIT 2")] != [1]:
        raise OperationError("Unsupported mission extension version.")


def install(store) -> None:
    with store.transaction() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='m5_meta'").fetchone():
            for sql in DDL:
                db.execute(sql)
            db.execute("INSERT INTO m5_meta VALUES(2)")
        versions = [row[0] for row in db.execute("SELECT version FROM m5_meta LIMIT 2")]
        if versions == [1]:
            db.execute("ALTER TABLE m5_objective ADD COLUMN initial_grant TEXT REFERENCES m5_grant(id)")
            db.execute("DROP TABLE m5_meta")
            db.execute(DDL[0])
            db.execute("INSERT INTO m5_meta VALUES(2)")
        elif versions != [2]:
            raise OperationError("Unsupported mission schema.")


def record(db, mission: str, kind: str, subject: str) -> None:
    if db.execute("INSERT INTO m5_event(mission,kind,subject,at) VALUES(?,?,?,?)",
                  (mission, kind, subject, int(time.time()))).rowcount != 1:
        raise OperationError("Mission audit failed.")


def mission(db, ops, key: str, project: str):
    row = db.execute("SELECT * FROM m5_mission WHERE id=? AND owner=? AND project=? AND node=?",
                     (identifier(key), ops.owner, project, ops.store.node)).fetchone()
    if row is None:
        raise OperationError("Mission unavailable in this project.")
    return row


def store_identity(db) -> str:
    path = Path(db.execute("PRAGMA database_list").fetchone()[2])
    if not private_store(path):
        raise OperationError("Standing grants require verified private local storage.")
    info = path.stat()
    return f"{info.st_dev}/{info.st_ino}"


def valid_grant(db, row, grant_id: str):
    grant = db.execute("SELECT * FROM m5_grant WHERE mission=? AND id=?", (row["id"], grant_id)).fetchone()
    now = int(time.time())
    if (row["state"] != "active" or not grant or grant["revoked"] is not None
            or not grant["issued"] <= now < grant["expires"]):
        raise OperationError("Mission or standing grant is inactive.")
    if grant["storage"] != store_identity(db):
        raise OperationError("Standing grant belongs to another storage instance.")
    return grant


def check_job(db, job: str, request: str) -> None:
    if not request.startswith("m5:"):
        return
    row = db.execute("""SELECT m.*,g.grant_id,o.cancelled,g.version,j.cap,j.args
        FROM m5_job g JOIN m5_objective o ON o.id=g.objective JOIN m5_mission m ON m.id=o.mission
        JOIN op_job j ON j.id=g.job AND j.owner=m.owner AND j.project=m.project
        WHERE g.job=? AND g.version=(SELECT max(version) FROM m5_revision WHERE objective=o.id)""",
                     (job,)).fetchone()
    if not row or row["cancelled"] is not None:
        raise OperationError("Mission job binding is inactive.")
    valid_grant(db, row, row["grant_id"])
    if {"cap": row["cap"], "args": read_json(row["args"])} not in read_json(row["scope"]):
        raise OperationError("Mission operation exceeds approved scope.")


def new_id() -> str:
    return uuid4().hex
