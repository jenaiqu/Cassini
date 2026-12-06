"""Scoped, bounded mission views and local research provenance."""
import time

from cassini.knowledge_types import encoded, identifier, read_json, screened, string
from cassini.mission_store import mission, new_id, record
from cassini.mission_work import _objective
from cassini.op_contracts import OperationError


def _progress(db, key):
    rows = [dict(r) for r in db.execute("""SELECT o.id,o.parent,o.ordinal,o.rationale,o.cancelled,o.initial_grant,
        r.version,r.item,j.id AS job,j.state AS job_state,l.grant_id
        FROM m5_objective o LEFT JOIN m5_revision r ON r.objective=o.id
        AND r.version=(SELECT max(version) FROM m5_revision WHERE objective=o.id)
        LEFT JOIN m5_job l ON l.objective=r.objective AND l.version=r.version
        LEFT JOIN op_job j ON j.id=l.job WHERE o.mission=? ORDER BY o.created,o.request,o.ordinal""", (key,))]
    dependencies = {}
    for a, b in db.execute("""SELECT d.objective,d.prerequisite FROM m5_dependency d
                   JOIN m5_objective o ON o.id=d.objective WHERE o.mission=? ORDER BY d.prerequisite""", (key,)):
        dependencies.setdefault(a, []).append(b)
    states = {row["id"]: row["job_state"] for row in rows}
    children_by_parent = {}
    for row in rows:
        children_by_parent.setdefault(row["parent"], []).append(row["job_state"])
    for row in rows:
        after = dependencies.get(row["id"], [])
        row["after"] = after
        row["item"] = read_json(row["item"]) if row["item"] else None
        if row["job_state"] == "completed":
            row["state"] = "verified"
        elif row["cancelled"] is not None:
            row["state"] = "cancelled"
        elif not row["parent"]:
            children = children_by_parent.get(row["id"], ())
            row["state"] = "verified" if children and all(state == "completed" for state in children) else "open"
        else:
            blocked = any(states[dep] != "completed" for dep in after)
            row["state"] = row["job_state"] or ("blocked" if blocked else "ready")
    return rows


def inspect(service, project: str, key: str, view: str, subject: str | None = None, before: int = 2**63-1):
    result = _inspect(service, project, key, view, subject, before)
    rows = result if isinstance(result, list) else result["objectives"]
    for row in rows:
        screened(row, service.ops.runtime._contains_key)
    return result


def _inspect(service, project: str, key: str, view: str, subject: str | None = None, before: int = 2**63-1):
    if type(before) is not int or not 1 <= before < 2**63:
        raise OperationError("Invalid inspection cursor.")
    queries = {
        "audit": "SELECT * FROM m5_event WHERE mission=? AND seq<? ORDER BY seq DESC LIMIT 20",
        "research": "SELECT rowid AS cursor,* FROM m5_research WHERE mission=? AND rowid<? ORDER BY rowid DESC LIMIT 20",
        "grants": "SELECT rowid AS cursor,* FROM m5_grant WHERE mission=? AND rowid<? ORDER BY rowid DESC LIMIT 20",
        "checkpoints": "SELECT rowid AS cursor,id,at FROM m5_checkpoint WHERE mission=? AND rowid<? "
                       "ORDER BY rowid DESC LIMIT 20",
    }
    with service.ops.store.transaction(False) as db:
        mission(db, service.ops, key, service.scope(project))
        if view == "progress":
            return _progress(db, key)
        if view == "history":
            _objective(db, subject, key)
            return [dict(r) for r in db.execute("""SELECT r.*, j.state,j.id AS job FROM m5_revision r
                LEFT JOIN m5_job l ON l.objective=r.objective AND l.version=r.version
                LEFT JOIN op_job j ON j.id=l.job WHERE r.objective=? AND r.version<? ORDER BY r.version DESC LIMIT 20""",
                                                (subject, before))]
        if view == "restore":
            row = db.execute("SELECT snapshot FROM m5_checkpoint WHERE mission=? AND id=?",
                             (key, identifier(subject))).fetchone()
            if not row:
                raise OperationError("Checkpoint unavailable.")
            return read_json(row["snapshot"], 524288)
        if view not in queries:
            raise OperationError("Unknown mission inspection view.")
        return [dict(r) for r in db.execute(queries[view], (key, before))]


def checkpoint(service, project: str, key: str) -> str:
    id_ = new_id()
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, service.scope(project))
        snapshot = {"mission": key, "state": row["state"], "objectives": [
            {k: o[k] for k in ("id","state","version","job","grant_id","after")} for o in _progress(db, key)
        ]}
        data = encoded(snapshot)
        if len(data.encode()) > 524288:
            raise OperationError("Mission checkpoint is oversized.")
        db.execute("INSERT INTO m5_checkpoint VALUES(?,?,?,?)", (id_, key, data, int(time.time())))
        record(db, key, "checkpoint", id_)
    return id_


def retain(service, project: str, key: str, objective: str, kind: str, body: str, refs: list) -> str:
    if kind not in ("question","hypothesis","method","observation","contradiction","gap","failed",
                    "uncertainty","proposed_decision"):
        raise OperationError("Unsupported research record kind.")
    body = string(body, 2000)
    if not isinstance(refs, list) or len(refs) > 8:
        raise OperationError("Invalid research references.")
    project = service.scope(project)
    screened([body, refs], service.ops.runtime._contains_key)
    evidence = []
    for ref in refs:
        if not isinstance(ref, dict) or ref.keys() != {"id","revision"}:
            raise OperationError("Expected evidence revision reference.")
        entity = service.ops.runtime.knowledge.store.get(identifier(ref["id"]), project=project)
        if type(ref["revision"]) is not int or ref["revision"] != entity.revision:
            raise OperationError("Evidence revision is stale.")
        evidence.append({"id":entity.id,"revision":entity.revision,"node":entity.origin})
    id_ = new_id()
    with service.ops.store.transaction() as db:
        mission(db, service.ops, key, project)
        _objective(db, objective, key)
        db.execute("INSERT INTO m5_research VALUES(?,?,?,?,?,?,?)",
                   (id_, key, objective, kind, body, encoded(evidence), int(time.time())))
        record(db, key, "research_recorded", id_)
    return id_
