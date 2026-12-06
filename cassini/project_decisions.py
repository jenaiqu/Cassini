"""Owner-confirmed project history. Decisions are records, never permission grants."""
import time

from cassini.knowledge_types import digest, encoded, identifier, read_json, screened, string
from cassini.mission_store import extension, new_id, store_identity
from cassini.op_contracts import OperationError
from cassini.op_execution import confirm_terminal


def _scope(service, project):
    return service.ops.store.node, service.ops.owner, service.scope(project)


def _sources(service, project, refs):
    if not isinstance(refs, list) or not 1 <= len(refs) <= 8:
        raise OperationError("Provide one to eight exact knowledge source revisions.")
    sources = []
    store = service.ops.runtime.knowledge.store
    with store.transaction(write=False):
        for ref in refs:
            if not isinstance(ref, dict) or ref.keys() != {"id", "revision"}:
                raise OperationError("Expected a knowledge revision reference.")
            item = store.get(identifier(ref["id"]), project=project)
            if type(ref["revision"]) is not int or item.revision != ref["revision"]:
                raise OperationError("Decision source revision is stale.")
            sources.append(dict(id=item.id, revision=item.revision, node=item.origin))
    return sources


def _previous(db, previous, scope):
    if previous is None:
        return
    row = db.execute("""SELECT id FROM m5_decision d WHERE id=? AND node=? AND owner=? AND project=?
         AND NOT EXISTS(SELECT 1 FROM m5_decision successor WHERE successor.previous=d.id)""",
                     (identifier(previous), *scope)).fetchone()
    if not row:
        raise OperationError("Decision is unavailable or already superseded.")


def confirm(service, project: str, statement: str, rationale: str, refs: list, previous: str | None = None) -> dict:
    scope = _scope(service, project)
    statement, rationale = string(statement, 2000), string(rationale, 1000)
    screened([statement, rationale, refs, previous], service.ops.runtime._contains_key)
    sources = _sources(service, scope[2], refs)
    with service.ops.store.transaction() as db:
        extension(db)
        _previous(db, previous, scope)
        storage = store_identity(db)
    preview = dict(node=scope[0], owner=scope[1], project=scope[2], statement=statement,
                   rationale=rationale, sources=sources, previous=previous, storage=storage,
                   authority="owner_terminal")
    started = time.monotonic()
    if not confirm_terminal(preview, "Review project decision and supersession"):
        raise OperationError("Owner declined project decision.")
    if time.monotonic() - started >= 300:
        raise OperationError("Project decision preview expired.")
    key, now = new_id(), int(time.time())
    with service.ops.store.transaction() as db:
        _previous(db, previous, scope)
        if storage != store_identity(db) or sources != _sources(service, scope[2], refs):
            raise OperationError("Project decision preview changed.")
        if db.execute("""INSERT INTO m5_decision(id,node,owner,project,statement,rationale,sources,previous,approved,binding)
                          VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (key, *scope, statement, rationale, encoded(sources), previous, now, digest(preview))).rowcount != 1:
            raise OperationError("Decision record was not committed.")
    return dict(id=key, approved=now, authority="owner_terminal")


def history(service, project: str, before: int = 2**63-1) -> list[dict]:
    scope = _scope(service, project)
    if type(before) is not int or not 1 <= before < 2**63:
        raise OperationError("Invalid decision cursor.")
    with service.ops.store.transaction(False) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='m5_extension'").fetchone():
            return []
        extension(db)
        rows = [dict(row) for row in db.execute("""SELECT d.*,s.id AS superseded_by FROM m5_decision d
                    LEFT JOIN m5_decision s ON s.previous=d.id AND s.node=d.node AND s.owner=d.owner
                     AND s.project=d.project WHERE d.node=? AND d.owner=? AND d.project=? AND d.seq<?
                    ORDER BY d.seq DESC LIMIT 20""", (*scope, before))]
    for row in rows:
        row["sources"] = read_json(row["sources"])
        row["authority"] = "owner_terminal"
        screened(row, service.ops.runtime._contains_key)
    return rows
