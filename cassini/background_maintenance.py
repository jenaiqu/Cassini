"""Incremental diagnostics over evidence targets already approved by a mission."""
import time

from cassini.background_store import audit
from cassini.knowledge_types import VISIBILITY, digest, encoded, read_json, screened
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
    finding = _diagnose(service.ops, project, entries[cursor], entries)
    screened(finding, service.ops.runtime._contains_key)
    if db.execute("INSERT OR IGNORE INTO bg_finding(mission,fingerprint,finding) VALUES(?,?,?)",
                  (key,digest(finding),encoded(finding))).rowcount:
        record(db,key,"maintenance_finding",finding["entity"])
    db.execute("""INSERT INTO bg_scan VALUES(?,?,?) ON CONFLICT(mission,grant_id)
                  DO UPDATE SET cursor=excluded.cursor""", (key,grant,cursor+1))
    record(db,key,"maintenance_inspected",finding["entity"])
    return dict(state="completed" if cursor+1 == len(entries) else "pending", inspected=cursor+1,
                findings_are_diagnostic=True)


def _diagnose(ops, project, item, entries):
    entity = item["args"]["entity"]
    with ops.runtime.knowledge.store.transaction(write=False) as db:
        query = db.execute("""SELECT e.kind,e.revision,e.visibility,r.seq,r.text,r.lifecycle,
            r.source_id,r.source_revision,s.kind AS source_kind,s.visibility AS source_visibility,
            sr.seq AS pinned_revision FROM kw_entity e
            LEFT JOIN kw_revision r ON r.entity=e.id AND r.seq=e.revision
            LEFT JOIN kw_entity s ON s.id=r.source_id AND s.project=e.project
            LEFT JOIN kw_revision sr ON sr.entity=s.id AND sr.seq=r.source_revision
            WHERE e.id=? AND e.project=?""", (entity, project))
        values = query.fetchone()
        if values is None:
            return dict(entity=entity, issues=["target_unavailable"])
        row = dict(zip((column[0] for column in query.description), values, strict=True))
        if row["seq"] is None:
            return dict(entity=entity, revision=row["revision"], issues=["missing_current_revision"])
        if row["lifecycle"] != "current":
            return dict(entity=entity, state="retired")
        issues = _provenance(row)
        broken, limited = _references(db, project, entity, row["revision"])
        if broken:
            issues.append("broken_relationship")
        result = (dict(entity=entity, revision=row["revision"]) if broken or limited
                  else observation(ops, project, item, skip_retired=True))
        approved = [entry["args"]["entity"] for entry in entries]
        return dict(result, issues=issues, duplicates=_duplicates(db, project, entity, row, approved),
                    relationship_limit_reached=limited)


def _provenance(row):
    if row["source_id"] is None and row["source_revision"] is None:
        if row["kind"] in ("claim", "evidence", "hypothesis", "procedure", "decision"):
            return ["missing_source_provenance"]
        return []
    if row["pinned_revision"] is None:
        return ["broken_source_reference"]
    if (row["source_kind"] != "source"
            or VISIBILITY.index(row["source_visibility"]) < VISIBILITY.index(row["visibility"])):
        return ["inconsistent_source_provenance"]
    return []


def _references(db, project, entity, revision):
    broken = limited = False
    for local, local_rev, remote, remote_rev in (("source", "sr", "target", "tr"), ("target", "tr", "source", "sr")):
        # A reference beyond this entity's current revision cannot be historical.
        future = db.execute(f"""SELECT 1 FROM kw_edge
            WHERE {local}=? AND {local_rev}>? LIMIT 1""", (entity, revision)).fetchone()
        broken |= future is not None
        # Column names come from the fixed pairs above; both lookups use revision indexes.
        rows = db.execute(f"""SELECT edge.project,r.seq FROM (
            SELECT project,{remote},{remote_rev} FROM kw_edge
            WHERE {local}=? AND {local_rev}=? ORDER BY relation,id LIMIT 33
            ) edge LEFT JOIN kw_entity e ON e.id=edge.{remote} AND e.project=?
            LEFT JOIN kw_revision r ON r.entity=e.id AND r.seq=edge.{remote_rev}""",
                          (entity, revision, project)).fetchall()
        limited |= len(rows) > 32
        broken |= any(scope != project or seq is None for scope, seq in rows[:32])
    return broken, limited


def _duplicates(db, project, entity, row, approved):
    placeholders = ",".join("?" for _ in approved)
    candidates = db.execute(f"""SELECT e.id,e.revision,r.text FROM kw_entity e
        JOIN kw_revision r ON r.entity=e.id AND r.seq=e.revision
        WHERE e.id IN ({placeholders}) AND e.project=? AND e.kind=? AND r.lifecycle='current'
        ORDER BY e.id""", (*approved, project, row["kind"]))
    text = " ".join(row["text"].split()).casefold()
    return [dict(id=key, revision=rev) for key, rev, content in candidates
            if key != entity and " ".join(content.split()).casefold() == text]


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
