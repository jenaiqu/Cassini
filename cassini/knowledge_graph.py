"""Revision-specific edges, bounded traversal and operator validation."""
import sqlite3
from collections import deque
from contextlib import contextmanager
from uuid import uuid4

from cassini.knowledge_store import KnowledgeStore
from cassini.knowledge_types import Edge, Entity, KnowledgeError, VISIBILITY, identifier, integer, one_of, string

RELATIONS = ("supports", "contradicts", "derived_from", "depends_on", "applies_to",
             "supersedes", "validated_by", "related_to")
SYMMETRIC = ("contradicts", "related_to")
ASSERTIONS = ("claim", "decision", "hypothesis", "procedure")
WALK_VM_STEPS = 500000
EDGE_SELECT = """SELECT g.id,g.source,g.relation,g.target,g.sr,g.tr,
    CASE WHEN x.edge IS NULL THEN g.state ELSE 'resolved' END,COALESCE(x.reason,g.reason)
    FROM kw_edge g LEFT JOIN kw_resolution x ON x.edge=g.id"""


def check_relation(relation: str, source_kind: str, target_kind: str) -> None:
    if relation == "supports" and (source_kind != "evidence" or target_kind not in ASSERTIONS):
        raise KnowledgeError("Evidence must support an assertion.")
    if relation == "validated_by" and (source_kind not in ASSERTIONS or target_kind != "evidence"):
        raise KnowledgeError("An assertion must be validated by evidence.")
    if relation == "contradicts" and (source_kind not in ASSERTIONS or target_kind not in ASSERTIONS):
        raise KnowledgeError("Contradiction requires two assertions.")
    if relation == "supersedes" and source_kind != target_kind:
        raise KnowledgeError("Supersession requires the same kind.")


@contextmanager
def _walk_budget(db):
    # The brain lock owns the connection for the whole walk. Count VM work across its queries.
    quantum = min(WALK_VM_STEPS, 1000)
    remaining = WALK_VM_STEPS

    def exhausted():
        nonlocal remaining
        remaining -= quantum
        return remaining <= 0

    db.set_progress_handler(exhausted, quantum)
    try:
        yield
    except sqlite3.OperationalError as exc:
        if exc.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT and remaining <= 0:
            raise KnowledgeError("Graph work limit reached. Narrow the relation or depth.") from None
        raise
    finally:
        db.set_progress_handler(None, 0)


class KnowledgeGraph:
    def __init__(self, store: KnowledgeStore):
        self.store = store

    def _insert(self, db, a: Entity, relation: str, b: Entity, state: str, reason: str) -> Edge:
        if relation in SYMMETRIC and a.id > b.id:
            a, b = b, a
        args = (a.id, relation, b.id, a.revision, b.revision)
        where = " WHERE g.source=? AND g.relation=? AND g.target=? AND g.sr=? AND g.tr=?"
        row = db.execute(EDGE_SELECT + where, args).fetchone()
        if row is None:
            db.execute("INSERT INTO kw_edge VALUES(?,?,?,?,?,?,?,?,?)",
                       (uuid4().hex, self.store.scope(a.project), *args, state, reason))
            row = db.execute(EDGE_SELECT + where, args).fetchone()
        elif row[6] != state and row[6] != "resolved":
            raise KnowledgeError("This relationship already has a different recorded state.")
        self.store.screen(list(row))
        return Edge(*row)

    def link(self, source: str, relation: str, target: str, *, project: str | None = None,
             candidate: bool = False, reason: str = "operator declaration") -> Edge:
        one_of(relation, RELATIONS)
        if type(candidate) is not bool or (candidate and relation not in SYMMETRIC):
            raise KnowledgeError("Invalid relationship state.")
        reason = string(reason, 500)
        self.store.screen(reason)
        with self.store.transaction() as db:
            a, b = (self.store.get(id, project=project) for id in (source, target))
            if a.id == b.id or a.lifecycle != "current" or b.lifecycle != "current":
                raise KnowledgeError("Two distinct active records are required.")
            if relation == "validated_by":
                raise KnowledgeError("Use an evidence validation operation.")
            check_relation(relation, a.kind, b.kind)
            if relation in ("depends_on", "supersedes"):
                self._check_acyclic(db, a, relation, b)
            return self._insert(db, a, relation, b, "candidate" if candidate else "declared", reason)

    @staticmethod
    def _check_acyclic(db, a: Entity, relation: str, b: Entity) -> None:
        # Count examined edges, including stale and duplicate targets, against one work limit.
        queue, seen, remaining = deque([(b.id, b.revision)]), {b.id}, 256
        while queue:
            id, rev = queue.popleft()
            rows = db.execute("""SELECT g.target,g.tr,t.revision FROM kw_edge g JOIN kw_entity t
                ON t.id=g.target WHERE g.source=? AND g.sr=? AND g.relation=? LIMIT ?""",
                              (id, rev, relation, remaining + 1))
            for target, linked, current in rows:
                remaining -= 1
                if remaining < 0 or (linked == current and target == a.id):
                    raise KnowledgeError("Cyclic or excessively deep dependency.")
                if linked == current and target not in seen:
                    queue.append((target, current))
                    seen.add(target)

    def _adjacent(self, db, id: str, relation: str | None, direction: str,
                  limit: int, public: bool) -> list[Edge]:
        rows = {}
        for side, orientation in (("source", "out"), ("target", "in")):
            condition = " AND g.relation=?" if relation else ""
            if direction not in ("both", orientation):
                if relation is not None:
                    continue
                condition = " AND g.relation IN ('contradicts','related_to')"
            visible = " AND a.visibility!='private' AND b.visibility!='private'" if public else ""
            sql = EDGE_SELECT + f"""
                JOIN kw_entity a ON a.id=g.source AND a.revision=g.sr
                JOIN kw_entity b ON b.id=g.target AND b.revision=g.tr
                WHERE g.{side}=? AND a.project=b.project {condition} {visible} ORDER BY g.relation,g.id LIMIT ?"""
            args = (id, relation, limit) if relation else (id, limit)
            for row in db.execute(sql, args):
                self.store.screen(list(row))
                rows[row[0]] = Edge(*row)
        return sorted(rows.values(), key=lambda edge: (edge.relation, edge.id))[:limit]

    def walk(self, id: str, *, project: str | None = None, relation: str | None = None,
             direction: str = "both", depth: int = 1, limit: int = 20,
             for_context: bool = False) -> list[Edge]:
        depth, limit = integer(depth, 4), integer(limit, 64)
        one_of(direction, ("out", "in", "both"))
        if relation is not None:
            one_of(relation, RELATIONS)
            if relation in SYMMETRIC:
                direction = "both"
        with self.store.transaction(write=False) as db, _walk_budget(db):
            start = self.store.get(id, project=project)
            if for_context and start.visibility == "private":
                raise KnowledgeError("Record unavailable for context.")
            queue, visited, edges = deque([(id, 0)]), {id}, {}
            while queue and len(edges) < limit:
                current, level = queue.popleft()
                if level >= depth:
                    continue
                for edge in self._adjacent(db, current, relation, direction, limit, for_context):
                    edges[edge.id] = edge
                    other = edge.target if edge.source == current else edge.source
                    if other not in visited:
                        visited.add(other)
                        queue.append((other, level + 1))
                    if len(edges) == limit:
                        break
            return list(edges.values())

    def resolve(self, edge_id: str, reason: str, *, project: str | None = None) -> Edge:
        reason = string(reason, 500)
        self.store.screen(reason)
        with self.store.transaction() as db:
            args = (identifier(edge_id), self.store.scope(project))
            where = " WHERE g.id=? AND g.project=? AND g.relation='contradicts'"
            row = db.execute(EDGE_SELECT + where, args).fetchone()
            if row is None or (row[6] == "resolved" and row[7] != reason):
                raise KnowledgeError("Conflict unavailable or already resolved.")
            db.execute("INSERT OR IGNORE INTO kw_resolution VALUES(?,?,?)", (edge_id, reason, self.store.now()))
            row = db.execute(EDGE_SELECT + where, args).fetchone()
            self.store.screen(list(row))
            return Edge(*row)

    def validate(self, id: str, status: str, *, evidence_id: str, expected_revision: int,
                 reason: str, project: str | None = None) -> Entity:
        one_of(status, ("supported", "validated", "demonstrated"))
        reason = string(reason, 500)
        self.store.screen(reason)
        with self.store.transaction() as db:
            item = self.store.get(id, project=project)
            ev = self.store.get(evidence_id, project=project)
            if item.kind not in ASSERTIONS or ev.kind != "evidence" or not ev.source_id:
                raise KnowledgeError("A sourced evidence record and assertion are required.")
            src = self.store.get(ev.source_id, project=project)
            if (item.revision != integer(expected_revision, 2**31-1) or src.revision != ev.source_revision
                    or any(rec.lifecycle != "current" for rec in (item, ev, src))):
                raise KnowledgeError("Stale or inactive validation input.")
            if VISIBILITY.index(ev.visibility) < VISIBILITY.index(item.visibility):
                raise KnowledgeError("Evidence disclosure scope is narrower than the assertion.")
            if src.data["type"] in ("unknown", "model", "interaction"):
                raise KnowledgeError("Independent source provenance is required.")
            if status != "supported" and self._disputed(db, item):
                raise KnowledgeError("Resolve conflicting evidence before validation.")
            if status == "demonstrated" and (src.data["type"] != "experiment" or
                    ev.data.get("outcome") != "success" or not ev.data.get("conditions")):
                raise KnowledgeError("Documented successful experimental evidence is required.")
            if item.kind == "procedure" and ev.data.get("outcome") != "success":
                raise KnowledgeError("Procedural validation requires a successful recorded outcome.")
            db.execute("INSERT OR IGNORE INTO kw_validation(entity,rev,status,evidence,er,reason,at) "
                       "VALUES(?,?,?,?,?,?,?)", (id, item.revision, status, ev.id, ev.revision,
                                                reason, self.store.now()))
            self._insert(db, ev, "supports", item, "declared", "recorded evidence")
            self._insert(db, item, "validated_by", ev, "declared", "validation record")
            return self.store.get(id, project=project)

    @staticmethod
    def _disputed(db, item: Entity) -> bool:
        return db.execute("""SELECT 1 FROM kw_edge g
            JOIN kw_entity a ON a.id=g.source AND a.revision=g.sr
            JOIN kw_entity b ON b.id=g.target AND b.revision=g.tr
            WHERE (g.source=? OR g.target=?) AND g.relation='contradicts'
            AND NOT EXISTS(SELECT 1 FROM kw_resolution WHERE edge=g.id) LIMIT 1""",
                          (item.id, item.id)).fetchone() is not None

    def validations(self, id: str, *, project: str | None = None, limit: int = 20) -> list[dict]:
        with self.store.transaction(write=False) as db:
            self.store.get(id, project=project)
            rows = db.execute("""SELECT rev,status,evidence,er,reason,at FROM kw_validation
                WHERE entity=? ORDER BY id DESC LIMIT ?""", (id, integer(limit, 50)))
            results = [dict(revision=r, status=s, evidence=e, evidence_revision=v, reason=m, at=t)
                       for r, s, e, v, m, t in rows]
            self.store.screen(results)
            return results

    def relationship_history(self, id: str, revision: int, *, project: str | None = None,
                             limit: int = 20) -> list[dict]:
        with self.store.transaction(write=False) as db:
            item = self.store.get(id, project=project)
            integer(revision, item.revision)
            rows = db.execute("""SELECT g.id,g.source,g.relation,g.target,g.sr,g.tr,g.state,g.reason,
                x.reason,x.at FROM kw_edge g LEFT JOIN kw_resolution x ON x.edge=g.id
                WHERE g.project=? AND ((g.source=? AND g.sr=?) OR (g.target=? AND g.tr=?))
                ORDER BY g.id LIMIT ?""", (self.store.scope(project), id, revision, id, revision, integer(limit, 50)))
            results = [dict(id=row[0], source=row[1], relation=row[2], target=row[3], source_revision=row[4],
                            target_revision=row[5], declaration=row[6], reason=row[7],
                            resolution=row[8], resolved_at=row[9]) for row in rows]
            self.store.screen(results)
            return results
