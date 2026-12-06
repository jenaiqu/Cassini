"""Foreground mission progression through the existing operations service."""
import time

from cassini.contracts import Mode
from cassini.knowledge_types import encoded, identifier, read_json, screened, string
from cassini.mission_store import check_job, mission, new_id, record, valid_grant
from cassini.missions import item
from cassini.op_contracts import OperationError
from cassini.op_store import transition

# This bounds interactive graph inspection. It is independent of grant usage.
MAX_OBJECTIVES = 256


def _objective(db, key, owner_mission):
    row = db.execute("SELECT * FROM m5_objective WHERE id=? AND mission=?",
                     (identifier(key), owner_mission)).fetchone()
    if not row:
        raise OperationError("Objective unavailable.")
    return row


def _version(db, key):
    return db.execute("SELECT * FROM m5_revision WHERE objective=? ORDER BY version DESC LIMIT 1", (key,)).fetchone()


def generate(service, project: str, key: str, grant: str, request: str) -> dict:
    """Decompose the approved local workload into one objective and bounded children."""
    project = service.scope(project)
    identifier(request)
    screened([request, grant], service.ops.runtime._contains_key)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        old = db.execute("SELECT id FROM m5_objective WHERE mission=? AND request=? AND ordinal=-1",
                         (key, request)).fetchone()
        if old:
            return dict(id=old["id"], replay=True)
        scope = read_json(row["scope"])
        count = db.execute("SELECT COUNT(*) FROM m5_objective WHERE mission=?", (key,)).fetchone()[0]
        if count + 1 + len(scope) > MAX_OBJECTIVES:
            raise OperationError("Mission graph capacity reached.")
        root = _insert(db, key, None, request, -1, "Verify the owner's approved mission workload", None)
        previous = None
        for ordinal, entry in enumerate(scope):
            child = _insert(db, key, root, request, ordinal, "Verify this approved capability result", entry)
            if previous:
                db.execute("INSERT INTO m5_dependency VALUES(?,?)", (child, previous))
            previous = child
        record(db, key, "objectives_generated", root)
    return dict(id=root, replay=False)


def _insert(db, key, parent, request, ordinal, rationale, entry):
    id_ = new_id()
    db.execute("INSERT INTO m5_objective VALUES(?,?,?,?,?,?,?,NULL)",
               (id_, key, parent, request, ordinal, rationale, int(time.time())))
    if entry is not None:
        db.execute("INSERT INTO m5_revision VALUES(?,1,?,?)", (id_, encoded(entry), rationale))
    return id_


def _dependencies(db, objective):
    return [r[0] for r in db.execute("SELECT prerequisite FROM m5_dependency WHERE objective=? ORDER BY prerequisite",
                                     (objective,))]


def add_dependency(service, project: str, key: str, objective: str, prerequisite: str) -> None:
    with service.ops.store.transaction() as db:
        mission(db, service.ops, key, service.scope(project))
        a, b = (_objective(db, node, key) for node in (objective, prerequisite))
        if not a["parent"] or not b["parent"] or a["id"] == b["id"]:
            raise OperationError("Dependency requires distinct executable objectives.")
        _ensure_unlinked(db, objective)
        cycle = db.execute("""WITH RECURSIVE ancestors(id) AS (
              SELECT ? UNION SELECT d.prerequisite FROM m5_dependency d JOIN ancestors a ON d.objective=a.id)
              SELECT 1 FROM ancestors WHERE id=?""", (prerequisite, objective)).fetchone()
        if cycle:
            raise OperationError("Objective dependency cycle.")
        db.execute("INSERT OR IGNORE INTO m5_dependency VALUES(?,?)", (objective, prerequisite))
        record(db, key, "dependency_added", objective)


def _ensure_unlinked(db, objective):
    if db.execute("SELECT 1 FROM m5_job WHERE objective=? LIMIT 1", (objective,)).fetchone():
        raise OperationError("An objective with admitted work is immutable for this operation.")


def revise(service, project: str, key: str, objective: str, expected: int, entry: dict, reason: str) -> int:
    project = service.scope(project)
    clean = item(service.ops, entry, project)
    reason = string(reason, 500)
    screened(reason, service.ops.runtime._contains_key)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        obj = _objective(db, objective, key)
        previous = _version(db, objective)
        if row["state"] != "active" or obj["cancelled"] is not None or clean not in read_json(row["scope"]):
            raise OperationError("Plan revision exceeds active mission scope.")
        if not previous or previous["version"] != expected:
            raise OperationError("Plan revision is stale.")
        statuses = db.execute("""SELECT j.state FROM m5_job l JOIN op_job j ON j.id=l.job
                                 WHERE l.objective=?""", (objective,))
        if any(r[0] not in ("failed","interrupted","cancelled") for r in statuses):
            raise OperationError("Resolve existing work before changing the plan.")
        db.execute("INSERT INTO m5_revision VALUES(?,?,?,?)", (objective, expected+1, encoded(clean), reason))
        record(db, key, "plan_revised", objective)
    return expected+1


def _job(db, objective, version):
    return db.execute("""SELECT j.id,j.state,l.grant_id FROM m5_job l JOIN op_job j ON j.id=l.job
                         WHERE l.objective=? AND l.version=?""", (objective, version)).fetchone()


def _finished(db, objective):
    rev = _version(db, objective)
    job = _job(db, objective, rev["version"]) if rev else None
    return job and job["state"] == "completed"


def _next_job(db, service, row, obj, grant):
    previous = _version(db, obj["id"])
    parent = _objective(db, obj["parent"], row["id"]) if obj["parent"] else None
    if not previous or not parent or obj["cancelled"] is not None or parent["cancelled"] is not None:
        raise OperationError("Objective cannot execute.")
    if any(not _finished(db, key) for key in _dependencies(db, obj["id"])):
        raise OperationError("Objective is blocked by an unverified prerequisite.")
    old = _job(db, obj["id"], previous["version"])
    if old:
        if old["grant_id"] != grant:
            raise OperationError("Previous job has different authority. Reconcile it before replanning.")
        return old["id"]
    limit = db.execute("""SELECT 1 FROM m5_job l JOIN m5_objective o ON o.id=l.objective
          JOIN op_job j ON j.id=l.job WHERE o.mission=? AND
          (j.state IN ('queued','running','recovery_required') OR j.created>=?) LIMIT 1""",
                       (row["id"], int(time.time()))).fetchone()
    if limit:
        raise OperationError("Mission already has work in flight or reached its admission rate.")
    entry = read_json(previous["item"])
    if entry not in read_json(row["scope"]):
        raise OperationError("Operation is outside the approved mission scope.")
    request = f"m5:{obj['id']}:{previous['version']}"
    job = service.ops._propose(db, request, entry["cap"], entry["args"], row["project"], Mode.LIMITED)
    if db.execute("INSERT INTO m5_job VALUES(?,?,?,?)",
                  (job["id"], obj["id"], previous["version"], grant)).rowcount != 1:
        raise OperationError("Mission job linkage failed.")
    check_job(db, job["id"], request)
    if job["state"] != "proposed":
        raise OperationError("Mission requires an independently allowed capability.")
    transition(db, job["id"], "queued")
    record(db, row["id"], "job_admitted", job["id"])
    return job["id"]


def advance(service, project: str, key: str, grant: str, objective: str) -> dict:
    project = service.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        id_ = _next_job(db, service, row, _objective(db, objective, key), grant)
    return service.ops.run(id_, project=project)


def cancel(service, project: str, key: str, objective: str) -> None:
    project = service.scope(project)
    with service.ops.store.transaction() as db:
        mission(db, service.ops, key, project)
        _objective(db, objective, key)
        db.execute("UPDATE m5_objective SET cancelled=? WHERE id=? OR parent=?",
                   (int(time.time()), objective, objective))
        jobs = db.execute("""SELECT j.id,j.state FROM m5_job l JOIN m5_objective o ON o.id=l.objective
            JOIN op_job j ON j.id=l.job WHERE (o.id=? OR o.parent=?) AND j.state IN ('queued','proposed')""",
                          (objective, objective)).fetchall()
        for row in jobs:
            transition(db, row["id"], "cancelled")
        record(db, key, "objective_cancelled", objective)
