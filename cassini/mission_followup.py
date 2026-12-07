"""Bounded evidence-driven objective discovery and read-only plan repair."""
from cassini.knowledge_types import digest, encoded, identifier, read_json, screened
from cassini.mission_store import extension, mission, record, valid_grant
from cassini.mission_work import (
    MAX_OBJECTIVES, _dependencies, _finished, _insert, _objective, _version, advance,
)
from cassini.op_contracts import OperationError
from cassini.op_store import transition

def observation(ops, project: str, entry: dict, *, skip_retired: bool = False) -> dict:
    if entry["cap"] != "knowledge.evidence":
        return {}
    entity = entry["args"]["entity"]
    web = ops.runtime.knowledge
    with web.store.transaction(write=False):
        current = web.store.get(entity, project=project)
        if current.lifecycle != "current":
            if skip_retired:
                return {}
            raise OperationError("Evidence target is no longer current.")
        evidence = ops.evidence(entity, project)
        gaps = web.reason(entity, "gaps", project=project, limit=20)["gaps"]
    return dict(entity=entity, revision=current.revision, node=current.origin, gaps=len(gaps),
                binding=digest(evidence), context=digest(gaps))


def _candidate(service, db, row):
    notes = list(db.execute("""SELECT id,evidence FROM m5_research WHERE mission=?
      AND kind IN ('gap','uncertainty','contradiction') ORDER BY rowid DESC LIMIT 32""", (row["id"],)))
    choices = []
    for entry in read_json(row["scope"]):
        basis = observation(service.ops, row["project"], entry, skip_retired=True)
        if not basis:
            continue
        research = _research(notes, basis)
        if not basis["gaps"] and research is None:
            continue
        if research:
            basis["research"] = research
        rationale = "Inspect unresolved evidence " + digest({k: v for k, v in basis.items() if k != "research"})
        exists = db.execute("SELECT 1 FROM m5_objective WHERE mission=? AND rationale=? AND ordinal=-1",
                            (row["id"], rationale)).fetchone()
        if not exists:
            choices.append((-basis["gaps"], basis["entity"], rationale, entry, basis))
    return min(choices, default=None)


def _research(notes, basis):
    reference = {"id":basis["entity"], "revision":basis["revision"], "node":basis["node"]}
    return next((note["id"] for note in notes if reference in read_json(note["evidence"])), None)


def discover(service, project: str, key: str, grant: str, request: str) -> dict:
    """Select one unresolved issue from the exact evidence IDs already approved."""
    project = service.scope(project)
    identifier(request)
    screened([key, grant, request], service.ops.runtime._contains_key)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        return discover_in_transaction(service, db, row, grant, request)


def discover_in_transaction(service, db, row, grant: str, request: str) -> dict:
    key = row["id"]
    extension(db)
    prior = db.execute("""SELECT o.id,o.rationale FROM m5_objective o WHERE o.mission=?
                          AND o.request=? AND o.ordinal=-1""", (key, request)).fetchone()
    if prior:
        if not prior["rationale"].startswith("Inspect unresolved evidence "):
            raise OperationError("Conflicting objective request identity.")
        return dict(id=prior["id"], replay=True)
    candidate = _candidate(service, db, row)
    if candidate is None:
        return dict(state="no_new_gap")
    _, _, rationale, entry, basis = candidate
    if db.execute("SELECT count(*) FROM m5_objective WHERE mission=?", (key,)).fetchone()[0]+2 > MAX_OBJECTIVES:
        raise OperationError("Mission graph capacity reached.")
    root = _insert(db, key, None, grant, request, -1, rationale, None)
    child = _insert(db, key, root, grant, request, 0, rationale, entry)
    db.execute("INSERT INTO m5_basis VALUES(?,1,?)", (child, encoded(dict(basis, dependencies={}))))
    record(db, key, "evidence_objective_discovered", root)
    return dict(id=root, child=child, source=basis, replay=False)

def _disposition(db, objective, version):
    return db.execute("""SELECT j.id,j.state,j.binding,a.disposition FROM m5_job l
      JOIN op_job j ON j.id=l.job LEFT JOIN op_attempt a ON a.job=j.id
      WHERE l.objective=? AND l.version=?""", (objective, version)).fetchone()


def _repair_reason(db, objective, version, job, basis, blocked):
    old = db.execute("SELECT snapshot FROM m5_basis WHERE objective=? AND version=?",
                     (objective, version)).fetchone()
    changed = old and read_json(old["snapshot"]) != basis
    if blocked:
        return None
    if not job:
        return "evidence_or_dependency_changed" if changed else None
    if job["state"] in ("failed","interrupted") and job["disposition"] == "no_effect":
        retries = db.execute("SELECT count(*) FROM m5_revision WHERE objective=? AND reason='verified_no_effect'",
                             (objective,)).fetchone()[0]
        return "verified_no_effect" if retries < 2 else None
    if job["state"] == "queued" and job["disposition"] is None and "binding" in basis and basis["binding"] != job["binding"]:
        return "stale_evidence_binding"
    return None


def repair(service, project: str, key: str, grant: str, objective: str) -> dict:
    """Refresh one exact operation without changing prerequisites or replaying an uncertain effect."""
    project = service.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db, service.ops, key, project)
        valid_grant(db, row, grant)
        return repair_in_transaction(db,service,row,objective)


def repair_in_transaction(db, service, row, objective: str) -> dict:
    key, project = row["id"], row["project"]
    child = _objective(db, objective, key)
    if not child["parent"] or child["cancelled"] is not None:
        raise OperationError("An active child objective is required.")
    extension(db)
    current = _version(db, objective)
    entry = read_json(current["item"])
    if entry not in read_json(row["scope"]):
        raise OperationError("Revision would exceed approved scope.")
    deps = {key: bool(_finished(db, key)) for key in _dependencies(db, objective)}
    basis = dict(observation(service.ops, project, entry), dependencies=deps)
    old = db.execute("SELECT snapshot FROM m5_basis WHERE objective=? AND version=?",
                     (objective, current["version"])).fetchone()
    if old:
        original = read_json(old["snapshot"])
        if "research" in original and original.get("revision") == basis.get("revision"):
            basis["research"] = original["research"]
    version = current["version"]
    job = _disposition(db, objective, version)
    if job and (job["state"] in ("running", "recovery_required") or job["disposition"] == "unknown"):
        return dict(state="reconciliation_required", version=version)
    blocked = not all(deps.values())
    reason = _repair_reason(db, objective, version, job, basis, blocked)
    if not reason:
        if not job:
            db.execute("INSERT OR IGNORE INTO m5_basis VALUES(?,?,?)", (objective, version, encoded(basis)))
        return dict(state="blocked" if blocked else "unchanged", version=version)
    if job and job["state"] == "queued":
        transition(db, job["id"], "cancelled")
    db.execute("INSERT INTO m5_revision VALUES(?,?,?,?)", (objective, version+1, current["item"], reason))
    db.execute("INSERT INTO m5_basis VALUES(?,?,?)", (objective, version+1, encoded(basis)))
    record(db, key, "plan_repaired", objective)
    return dict(state="revised", version=version+1, reason=reason)



def advance_adaptive(service, project: str, key: str, grant: str, child: str) -> dict:
    change = repair(service, project, key, grant, child)
    if change["state"] in ("blocked", "reconciliation_required"):
        return change
    return dict(plan=change, receipt=advance(service, project, key, grant, child))
