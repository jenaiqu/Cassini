"""A bounded research session advances existing objective children and receipts."""
import time
from uuid import uuid4

from cassini.background_store import audit, schedule
from cassini.knowledge_types import encoded, identifier, read_json, screened
from cassini.mission_followup import discover_in_transaction
from cassini.mission_store import mission, valid_grant
from cassini.mission_work import _dependencies, _finished, _job, _objective, _version
from cassini.op_contracts import OperationError

DDL = """CREATE TABLE IF NOT EXISTS bg_research(
    id TEXT PRIMARY KEY,owner TEXT NOT NULL,project TEXT NOT NULL,mission TEXT NOT NULL REFERENCES m5_mission(id),
    objective TEXT NOT NULL REFERENCES m5_objective(id),grant_id TEXT NOT NULL REFERENCES m5_grant(id),
    expires INTEGER NOT NULL,state TEXT NOT NULL,schedule TEXT REFERENCES bg_schedule(id),
    checkpoint TEXT NOT NULL, UNIQUE(mission,objective))"""


def start(service, project: str, key: str, grant: str, root: str, duration: int = 300) -> str:
    _duration(duration)
    project = service.missions.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        return _start(db, service, row, grant, root, duration)


def discover(service, project: str, key: str, grant: str, request: str, duration: int = 300) -> dict:
    """Discover an authorized evidence gap and schedule it in one transaction."""
    _duration(duration)
    identifier(request)
    screened([key, grant, request], service.ops.runtime._contains_key)
    project = service.missions.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        objective = discover_in_transaction(service.missions, db, row, grant, request)
        if "id" not in objective:
            return objective
        session = _start(db, service, row, grant, objective["id"], duration)
        return dict(objective, session=session)


def _duration(duration):
    if type(duration) is not int or not 1 <= duration <= 3600:
        raise OperationError("Invalid research duration.")


def _start(db, service, row, grant, root, duration):
    key, project = row["id"], row["project"]
    obj = _objective(db, root, key)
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
               (id_, service.ops.owner, project, key, root, grant, int(time.time())+duration))
    audit(db, service.ops.owner, id_, "research_started")
    return id_


def _row(db, service, project, key):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_research'").fetchone():
        raise OperationError("Research session unavailable.")
    row = db.execute("SELECT * FROM bg_research WHERE id=? AND owner=? AND project=?",
                     (identifier(key),service.ops.owner,service.missions.scope(project))).fetchone()
    if not row:
        raise OperationError("Research session unavailable.")
    return row


def inspect(service, project: str, key: str) -> dict:
    with service.ops.store.transaction(False) as db:
        row = dict(_row(db,service,project,key))
        row["checkpoint"] = read_json(row["checkpoint"])
        row["report"] = _report(db, row)
    screened(row, service.ops.runtime._contains_key)
    return row


def _report(db, session):
    findings = []
    for receipt in session["checkpoint"]:
        verified = db.execute("""SELECT j.cap,j.result FROM op_job j
            JOIN op_attempt a ON a.job=j.id AND a.disposition='verified'
            JOIN m5_job l ON l.job=j.id JOIN m5_objective o ON o.id=l.objective
            WHERE j.id=? AND l.version=? AND o.id=? AND o.parent=? AND o.mission=?
            AND j.owner=? AND j.project=? AND j.state='completed'""",
            (receipt["job"], receipt["version"], receipt["objective"], session["objective"],
             session["mission"], session["owner"], session["project"])).fetchone()
        if not verified:
            raise OperationError("Research checkpoint has an unverifiable receipt.")
        result = read_json(verified["result"])
        if verified["cap"] == "knowledge.evidence":
            result = dict(entity=result["entity"], revision=result["revision"],
                          recorded_references=len(result["references"]))
        findings.append(dict(receipt, capability=verified["cap"], observation=result))
    return dict(state=session["state"], findings=findings, claim_verification="not_established")



def _checkpoint(db, session):
    children = db.execute("SELECT id,cancelled FROM m5_objective WHERE parent=? ORDER BY ordinal",
                          (session["objective"],)).fetchall()
    receipts, ready = [], None
    for child in children:
        key = child["id"]
        rev = _version(db,key)
        job = _job(db,key,rev["version"])
        if job and job["state"] == "completed" and db.execute(
            "SELECT 1 FROM op_attempt WHERE job=? AND disposition='verified'", (job["id"],)
        ).fetchone():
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
    prior = db.execute("SELECT grant_id,expires FROM bg_schedule WHERE mission=? AND objective=?",
                       (session["mission"], ready)).fetchone()
    if prior and (prior["grant_id"] != session["grant_id"] or prior["expires"] > session["expires"]):
        return "blocked", receipts, None
    task = service._enqueue(db,session["project"],session["mission"],session["grant_id"],ready,session["expires"])
    return "active", receipts, task


def progress(db, service, now: int) -> None:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_research'").fetchone():
        return
    session = db.execute("""SELECT r.* FROM bg_research r LEFT JOIN bg_schedule s ON r.schedule=s.id
        WHERE r.owner=? AND r.state='active' AND
        (r.expires<=? OR s.id IS NULL OR s.state NOT IN ('ready','claimed'))
        ORDER BY r.rowid LIMIT 1""", (service.ops.owner, now)).fetchone()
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
