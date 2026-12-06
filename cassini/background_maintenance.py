"""Incremental diagnostics over evidence targets already approved by a mission."""
import time

from cassini.background_store import audit
from cassini.knowledge_types import digest, encoded, read_json, screened
from cassini.mission_followup import observation
from cassini.mission_store import mission, record, valid_grant
from cassini.op_contracts import OperationError

DDL = (
    """CREATE TABLE IF NOT EXISTS bg_scan(
       mission TEXT NOT NULL REFERENCES m5_mission(id), grant_id TEXT NOT NULL REFERENCES m5_grant(id),
       cursor INTEGER NOT NULL, PRIMARY KEY(mission,grant_id))""",
    """CREATE TABLE IF NOT EXISTS bg_finding(
       seq INTEGER PRIMARY KEY, mission TEXT NOT NULL REFERENCES m5_mission(id),
       fingerprint TEXT NOT NULL, finding TEXT NOT NULL, UNIQUE(mission,fingerprint))""",
    "CREATE INDEX IF NOT EXISTS bg_finding_scope ON bg_finding(mission,seq)",
)


def scan(service, project: str, key: str, grant: str) -> dict:
    """Inspect one exact resource and atomically advance the scoped scan cursor."""
    from cassini.background import resource_ready

    project = service.missions.scope(project)
    if not resource_ready(service.ops.store.path):
        return dict(state="resource_wait")
    with service.ops.store.transaction() as db:
        row = mission(db,service.ops,key,project)
        valid_grant(db,row,grant)
        return _scan(db,service,row,grant)


def _scan(db, service, row, grant):
    key, project = row["id"], row["project"]
    for sql in DDL:
        db.execute(sql)
    entries = [v for v in read_json(row["scope"]) if v["cap"] == "knowledge.evidence"]
    previous = db.execute("SELECT cursor FROM bg_scan WHERE mission=? AND grant_id=?", (key,grant)).fetchone()
    cursor = previous[0] if previous else 0
    if cursor >= len(entries):
        return dict(state="completed", inspected=cursor)
    item = entries[cursor]
    result = observation(service.ops,project,item,skip_retired=True)
    finding = result or dict(entity=item["args"]["entity"], state="retired")
    if db.execute("INSERT OR IGNORE INTO bg_finding(mission,fingerprint,finding) VALUES(?,?,?)",
                  (key,digest(finding),encoded(finding))).rowcount:
        record(db,key,"maintenance_finding",finding["entity"])
    db.execute("""INSERT INTO bg_scan VALUES(?,?,?) ON CONFLICT(mission,grant_id)
                  DO UPDATE SET cursor=excluded.cursor""", (key,grant,cursor+1))
    record(db,key,"maintenance_inspected",finding["entity"])
    return dict(state="completed" if cursor+1 == len(entries) else "pending", inspected=cursor+1,
                findings_are_diagnostic=True)


def findings(service, project: str, key: str) -> list[dict]:
    with service.ops.store.transaction(False) as db:
        mission(db,service.ops,key,service.missions.scope(project))
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_finding'").fetchone():
            return []
        results = [read_json(r[0]) for r in db.execute(
            "SELECT finding FROM bg_finding WHERE mission=? ORDER BY seq DESC LIMIT 20", (key,))]
    for result in results:
        screened(result,service.ops.runtime._contains_key)
    return results



MAINTENANCE_DDL = """CREATE TABLE IF NOT EXISTS bg_maintenance(
    mission TEXT PRIMARY KEY REFERENCES m5_mission(id), owner TEXT NOT NULL, project TEXT NOT NULL,
    grant_id TEXT NOT NULL REFERENCES m5_grant(id), enabled INTEGER NOT NULL, due INTEGER NOT NULL)"""


def configure(service, project: str, key: str, grant: str, *, enabled: bool) -> None:
    project = service.missions.scope(project)
    with service.ops.store.transaction() as db:
        row = mission(db,service.ops,key,project)
        if enabled:
            valid_grant(db,row,grant)
        db.execute(MAINTENANCE_DDL)
        db.execute("""INSERT INTO bg_maintenance VALUES(?,?,?,?,?,?)
                      ON CONFLICT(mission) DO UPDATE SET enabled=excluded.enabled,
                      grant_id=excluded.grant_id,due=excluded.due""",
                   (key,service.ops.owner,project,grant,enabled,int(time.time())))
        audit(db,service.ops.owner,key,"maintenance_enabled" if enabled else "maintenance_cancelled")


def maintain(db, service, now: int) -> None:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bg_maintenance'").fetchone():
        return
    task = db.execute("""SELECT * FROM bg_maintenance WHERE owner=? AND enabled=1 AND due<=?
                         ORDER BY due,mission LIMIT 1""", (service.ops.owner,now)).fetchone()
    if not task:
        return
    key, grant = task["mission"], task["grant_id"]
    try:
        row = mission(db,service.ops,key,task["project"])
        valid_grant(db,row,grant)
    except OperationError:
        db.execute("UPDATE bg_maintenance SET enabled=0 WHERE mission=?", (key,))
        audit(db,service.ops.owner,key,"maintenance_authority_lost")
        return
    result = _scan(db,service,row,grant)
    finished = result["state"] == "completed"
    if finished:
        db.execute("UPDATE bg_scan SET cursor=0 WHERE mission=? AND grant_id=?", (key,grant))
    db.execute("UPDATE bg_maintenance SET due=? WHERE mission=?", (now+(300 if finished else 1),key))
