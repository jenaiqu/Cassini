"""A bounded research session advances existing objective children and receipts."""
import time
from uuid import uuid4

from cassini.background_store import audit, schedule
from cassini.knowledge_types import encoded, identifier, read_json
from cassini.mission_store import mission, valid_grant
from cassini.mission_work import _dependencies, _finished, _job, _objective, _version
from cassini.op_contracts import OperationError

DDL = """CREATE TABLE IF NOT EXISTS bg_research(
    id TEXT PRIMARY KEY,owner TEXT NOT NULL,project TEXT NOT NULL,mission TEXT NOT NULL REFERENCES m5_mission(id),
    objective TEXT NOT NULL REFERENCES m5_objective(id),grant_id TEXT NOT NULL REFERENCES m5_grant(id),
    expires INTEGER NOT NULL,state TEXT NOT NULL,schedule TEXT REFERENCES bg_schedule(id),
    checkpoint TEXT NOT NULL, UNIQUE(mission,objective))"""


def start(service, project: str, key: str, grant: str, root: str, duration: int = 300) -> str:
    if type(duration) is not int or not 1 <= duration <= 3600:
        raise OperationError("Invalid research duration.")
    project = service.missions.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db,service.ops,key,project)
        valid_grant(db,row,grant)
        obj = _objective(db,root,key)
        if obj["parent"] or obj["cancelled"] is not None:
            raise OperationError("Research requires a live primary objective.")
        db.execute(DDL)
        old = db.execute("SELECT id,grant_id FROM bg_research WHERE mission=? AND objective=?", (key,root)).fetchone()
        if old:
            if old["grant_id"] != grant:
                raise OperationError("Existing research session uses different authority.")
            return old["id"]
        id_ = uuid4().hex
        db.execute("INSERT INTO bg_research VALUES(?,?,?,?,?,?,?,'active',NULL,'[]')",
                   (id_,service.ops.owner,project,key,root,grant,int(time.time())+duration))
        audit(db,service.ops.owner,id_,"research_started")
        return id_


def _row(db, service, project, key):
    row = db.execute("SELECT * FROM bg_research WHERE id=? AND owner=? AND project=?",
                     (identifier(key),service.ops.owner,service.missions.scope(project))).fetchone()
    if not row:
        raise OperationError("Research session unavailable.")
    return row


def inspect(service, project: str, key: str) -> dict:
    with service.ops.store.transaction(False) as db:
        row = dict(_row(db,service,project,key))
    row["checkpoint"] = read_json(row["checkpoint"])
    return row


def _checkpoint(db, session):
    children = db.execute("SELECT id,cancelled FROM m5_objective WHERE parent=? ORDER BY ordinal",
                          (session["objective"],)).fetchall()
    receipts, ready = [], None
    for child in children:
        key = child["id"]
        rev = _version(db,key)
        job = _job(db,key,rev["version"])
        if job and job["state"] == "completed":
            receipts.append(dict(objective=key,version=rev["version"],job=job["id"]))
        elif not job and not child["cancelled"] and ready is None and all(
            _finished(db,dep) for dep in _dependencies(db,key)
        ):
            ready = key
    return children, receipts, ready


def _advance(db, service, session, now):
    children, receipts, ready = _checkpoint(db,session)
    root = _objective(db,session["objective"],session["mission"])
    if children and len(receipts) == len(children):
        return "completed", receipts, None
    if root["cancelled"] is not None:
        return "cancelled", receipts, None
    if now >= session["expires"]:
        return "expired", receipts, None
    if session["schedule"]:
        current = db.execute("SELECT state FROM bg_schedule WHERE id=?", (session["schedule"],)).fetchone()
        if current["state"] in ("ready","claimed"):
            return "active", receipts, session["schedule"]
        if current["state"] != "completed":
            return "blocked", receipts, session["schedule"]
    if ready is None:
        return "blocked", receipts, None
    try:
        row = mission(db,service.ops,session["mission"],session["project"])
        valid_grant(db,row,session["grant_id"])
    except OperationError:
        return "blocked", receipts, None
    task = service._enqueue(db,session["project"],session["mission"],session["grant_id"],ready,session["expires"])
    return "active", receipts, task


def progress(db, service, now: int) -> None:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_research'").fetchone():
        return
    session = db.execute("SELECT * FROM bg_research WHERE owner=? AND state='active' ORDER BY rowid LIMIT 1",
                         (service.ops.owner,)).fetchone()
    if not session:
        return
    state, receipts, task = _advance(db,service,session,now)
    payload = encoded(receipts)
    if (state, payload, task) != (session["state"],session["checkpoint"],session["schedule"]):
        db.execute("UPDATE bg_research SET state=?,checkpoint=?,schedule=? WHERE id=?",
                   (state,payload,task,session["id"]))
        audit(db,service.ops.owner,session["id"],"research_"+state)



def cancel(service, project: str, key: str) -> dict:
    with service.ops.store.transaction() as db:
        row = _row(db,service,project,key)
        if row["state"] in ("active","blocked"):
            if row["schedule"]:
                service._cancel(db,schedule(db,service.ops.owner,row["project"],row["schedule"]))
            _, receipts, _ = _checkpoint(db,row)
            db.execute("UPDATE bg_research SET state='cancelled',checkpoint=? WHERE id=?",
                       (encoded(receipts),key))
            audit(db,service.ops.owner,key,"research_cancelled")
    return inspect(service,project,key)
