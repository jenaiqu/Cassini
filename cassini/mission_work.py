"""Foreground mission progression through the existing operations service."""
import time

from cassini.contracts import Mode
from cassini.knowledge_types import digest, encoded, identifier, read_json, screened, string
from cassini.mission_store import check_job, mission, new_id, record, valid_grant
from cassini.missions import item
from cassini.op_contracts import OperationError
from cassini.op_plan import validate_plan
from cassini.op_planning import describe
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


def _workload(service, row, plan_id):
    scope = read_json(row["scope"])
    if plan_id is None:
        return [(entry, (i-1,) if i else ()) for i, entry in enumerate(scope)]
    proposal = describe(service.ops, plan_id, project=row["project"])
    if proposal["state"] != "draft":
        raise OperationError("A validated M4 plan draft is required.")
    plan = validate_plan(encoded(proposal["plan"]), service.ops.runtime._contains_key)
    positions = {step.id: i for i, step in enumerate(plan.steps)}
    workload = [(dict(cap=step.capability, args=read_json(step.args)),
                 tuple(positions[dep] for dep in step.after)) for step in plan.steps]
    if any(entry not in scope for entry, _ in workload):
        raise OperationError("Plan exceeds exact approved workload.")
    if len({encoded(entry) for entry, _ in workload}) != len(workload):
        raise OperationError("Plan repeats an operation.")
    return workload


def generate(service, project: str, key: str, grant: str, request: str, plan_id: str | None = None) -> dict:
    """Decompose approved work or adopt a previously validated, in-scope M4 draft."""
    project = service.scope(project)
    identifier(request)
    screened([request, grant, plan_id], service.ops.runtime._contains_key)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        old = db.execute("SELECT id,rationale FROM m5_objective WHERE mission=? AND request=? AND ordinal=-1",
                         (key, request)).fetchone()
        scope = _workload(service, row, plan_id)
        rationale = "Verify scoped workload " + digest([[entry, list(after)] for entry, after in scope])

        if old:
            if old["rationale"] != rationale:
                raise OperationError("Conflicting objective request identity.")
            return dict(id=old["id"], replay=True)
        duplicate = db.execute("SELECT id FROM m5_objective WHERE mission=? AND rationale=? AND ordinal=-1",
                               (key, rationale)).fetchone()
        if duplicate:
            raise OperationError("Mission already has this objective workload.")
        count = db.execute("SELECT COUNT(*) FROM m5_objective WHERE mission=?", (key,)).fetchone()[0]
        if count + 1 + len(scope) > MAX_OBJECTIVES:
            raise OperationError("Mission graph capacity reached.")
        root = _insert(db, key, None, grant, request, -1, rationale, None)
        children = []
        for ordinal, (entry, after) in enumerate(scope):
            child = _insert(db, key, root, grant, request, ordinal, "Verify this approved capability result", entry)
            for dep in after:
                db.execute("INSERT INTO m5_dependency VALUES(?,?)", (child, children[dep]))
            children.append(child)
        record(db, key, "objectives_generated", root)
    return dict(id=root, replay=False)


def _insert(db, key, parent, grant, request, ordinal, rationale, entry):
    id_ = new_id()
    db.execute("INSERT INTO m5_objective(id,mission,parent,initial_grant,request,ordinal,rationale,created) "
               "VALUES(?,?,?,?,?,?,?,?)",
               (id_, key, parent, grant, request, ordinal, rationale, int(time.time())))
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
        existing = _dependencies(db, objective)
        if prerequisite not in existing and len(existing) >= 32:
            raise OperationError("Objective prerequisite limit reached.")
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


def _ready_child(db, root):
    children = db.execute("SELECT * FROM m5_objective WHERE parent=? AND cancelled IS NULL ORDER BY ordinal", (root,))
    for child in children:
        current = _version(db, child["id"])
        job = _job(db, child["id"], current["version"])
        if (job is None or job["state"] == "queued") and all(
            _finished(db, dep) for dep in _dependencies(db, child["id"])
        ):
            return child
    raise OperationError("No ready child. Inspect progress and reconcile any unresolved attempt.")


def advance(service, project: str, key: str, grant: str, objective: str) -> dict:
    project = service.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        obj = _objective(db, objective, key)
        if not obj["parent"]:
            obj = _ready_child(db, obj["id"])
        id_ = _next_job(db, service, row, obj, grant)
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
