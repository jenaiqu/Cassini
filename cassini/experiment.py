"""Closed experiment specifications for registered, deterministic fixture work."""
from cassini.knowledge_types import digest, encoded, identifier, read_json, screened, string
from cassini.mission_store import mission, record, valid_grant
from cassini.mission_work import _objective, _version
from cassini.op_contracts import OperationError

DDL = """CREATE TABLE IF NOT EXISTS bg_experiment(
    id TEXT PRIMARY KEY, mission TEXT NOT NULL REFERENCES m5_mission(id),
    objective TEXT NOT NULL REFERENCES m5_objective(id), grant_id TEXT NOT NULL REFERENCES m5_grant(id),
    version INTEGER NOT NULL, spec TEXT NOT NULL, state TEXT NOT NULL,
    result TEXT, UNIQUE(mission,objective,version,spec))"""


def _spec(value, contains_key):
    if not isinstance(value, dict) or set(value) != {"label","expected","timeout_seconds"}:
        raise OperationError("Unexpected experiment fields.")
    screened(value,contains_key)
    label = string(value["label"],120)
    expected, timeout = value["expected"], value["timeout_seconds"]
    if type(expected) is not int or abs(expected) > 2**62 or type(timeout) is not int or not 1 <= timeout <= 60:
        raise OperationError("Experiment expectation or time budget is invalid.")
    return encoded(dict(label=label, expected=expected, timeout_seconds=timeout,
                        executor="in_process_fixture", filesystem="none", network="none",
                        processes="none", max_output_bytes=256))


def register(service, project: str, key: str, grant: str, objective: str, spec: dict) -> str:
    project = service.missions.scope(project)
    encoded_spec = _spec(spec, service.ops.runtime._contains_key)
    with service.ops.store.transaction() as db:
        row = mission(db,service.ops,key,project)
        valid_grant(db,row,grant)
        child = _objective(db,objective,key)
        rev = _version(db,objective)
        if (child["cancelled"] is not None or not rev or
                read_json(rev["item"])["cap"] != "math.multiply"):
            raise OperationError("Only an approved deterministic fixture may be registered.")
        if read_json(rev["item"]) not in read_json(row["scope"]):
            raise OperationError("Experiment input exceeds approved scope.")
        db.execute(DDL)
        id_ = digest([key,objective,rev["version"],encoded_spec])[:32]
        existing = db.execute("SELECT grant_id FROM bg_experiment WHERE id=?", (id_,)).fetchone()
        if existing and existing["grant_id"] != grant:
            raise OperationError("Experiment grant differs from its registration.")
        if not existing:
            db.execute("INSERT INTO bg_experiment VALUES(?,?,?,?,?,?,'proposed',NULL)",
                       (id_,key,objective,grant,rev["version"],encoded_spec))
            record(db,key,"experiment_proposed",id_)
        return id_


def inspect(service, project: str, key: str, experiment: str) -> dict:
    project = service.missions.scope(project)
    with service.ops.store.transaction(False) as db:
        mission(db,service.ops,key,project)
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_experiment'").fetchone()
        row = db.execute("SELECT * FROM bg_experiment WHERE id=? AND mission=?",
                         (identifier(experiment),key)).fetchone() if exists else None
        if not row:
            raise OperationError("Experiment unavailable.")
        result = dict(row)
    screened(result,service.ops.runtime._contains_key)
    return result


def evaluate(service, project: str, key: str, experiment: str) -> dict:
    """Compare an already verified M4 receipt with the preregistered oracle."""
    project = service.missions.scope(project)
    inspect(service,project,key,experiment)
    with service.ops.store.transaction() as db:
        row = mission(db,service.ops,key,project)
        exp = db.execute("SELECT * FROM bg_experiment WHERE id=? AND mission=?", (experiment,key)).fetchone()
        if exp["state"] != "proposed":
            return dict(exp)
        valid_grant(db,row,exp["grant_id"])
        child = _objective(db,exp["objective"],key)
        if child["cancelled"] is not None:
            raise OperationError("Experiment objective is cancelled.")
        from cassini.mission_work import _job
        candidate = _job(db,child["id"],exp["version"])
        if not candidate or candidate["state"] != "completed" or candidate["grant_id"] != exp["grant_id"]:
            raise OperationError("Experiment requires a verified M4 receipt under its registered grant.")
        job = service.ops.row(db,candidate["id"],project)
        result = read_json(job["result"])
        spec = read_json(exp["spec"])
        attempt = db.execute("SELECT started,finished,disposition FROM op_attempt WHERE job=?",
                             (job["id"],)).fetchone()
        if (not attempt or attempt["disposition"] != "verified" or
                not 0 <= attempt["finished"]-attempt["started"] <= spec["timeout_seconds"]):
            raise OperationError("Experiment receipt is outside the declared time budget.")
        outcome = dict(job=job["id"], matched=result == {"value":spec["expected"]})
        db.execute("UPDATE bg_experiment SET state='evaluated',result=? WHERE id=?", (encoded(outcome),experiment))
        record(db,key,"experiment_evaluated",experiment)
    return inspect(service,project,key,experiment)



def cancel(service, project: str, key: str, experiment: str) -> dict:
    inspect(service,project,key,experiment)
    with service.ops.store.transaction() as db:
        mission(db,service.ops,key,service.missions.scope(project))
        if db.execute("UPDATE bg_experiment SET state='cancelled' WHERE id=? AND mission=? AND state='proposed'",
                      (experiment,key)).rowcount:
            record(db,key,"experiment_cancelled",experiment)
    return inspect(service,project,key,experiment)
