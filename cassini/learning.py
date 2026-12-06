"""Operator-controlled acquisition and durable, idempotent proposal receipts."""
from dataclasses import asdict, dataclass
from uuid import uuid4

from cassini.knowledge_graph import KnowledgeGraph
from cassini.knowledge_types import (
    VISIBILITY, KnowledgeError, digest, encoded, fields, identifier, integer,
    one_of, read_json, string,
)

CATEGORIES = {"memory": "concept", "preference": "concept", "decision": "decision",
              "observation": "evidence", "fact": "claim", "inference": "hypothesis",
              "procedure": "procedure", "question": "question"}
MAX_PENDING = 2048
LEARNING_SCHEMA = (
    "CREATE TABLE kw_learning(version INTEGER PRIMARY KEY CHECK(version=1))",
    "INSERT INTO kw_learning VALUES(1)",
    "CREATE TABLE kw_policy(project TEXT PRIMARY KEY, automatic INTEGER NOT NULL CHECK(automatic IN (0,1)))",
    """CREATE TABLE kw_proposal(id TEXT PRIMARY KEY, project TEXT NOT NULL, category TEXT NOT NULL,
       text TEXT NOT NULL, data TEXT NOT NULL, visibility TEXT NOT NULL, source TEXT,
       source_revision INTEGER, outcome TEXT, outcome_revision INTEGER, target TEXT, target_revision INTEGER,
       mode TEXT NOT NULL, state TEXT NOT NULL, entity TEXT REFERENCES kw_entity(id),
       reason TEXT NOT NULL, receipt TEXT NOT NULL UNIQUE, created TEXT NOT NULL, updated TEXT NOT NULL,
       FOREIGN KEY(source,source_revision) REFERENCES kw_revision(entity,seq),
       FOREIGN KEY(target,target_revision) REFERENCES kw_revision(entity,seq),
       FOREIGN KEY(outcome,outcome_revision) REFERENCES kw_revision(entity,seq))""",
    "CREATE INDEX kw_pending ON kw_proposal(state,project,created,id)",
)
SELECT = """SELECT id,project,category,text,data,visibility,source,source_revision,outcome,
    outcome_revision,target,target_revision,mode,state,entity,reason FROM kw_proposal"""


@dataclass(frozen=True)
class Proposal:
    id: str | None
    project: str | None
    category: str
    text: str
    data: dict
    visibility: str
    source: str | None
    source_revision: int | None
    outcome: str | None
    outcome_revision: int | None
    target: str | None
    target_revision: int | None
    mode: str
    state: str
    entity: str | None
    reason: str


class LearningEngine:
    def __init__(self, graph: KnowledgeGraph):
        self.graph, self.store = graph, graph.store
        with self.store.transaction() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='kw_learning'").fetchone():
                for sql in LEARNING_SCHEMA:
                    db.execute(sql)
            if db.execute("SELECT version FROM kw_learning").fetchall() != [(1,)]:
                raise KnowledgeError("Unsupported learning schema.")

    def configure_auto(self, enabled: bool, *, project: str | None = None) -> None:
        if type(enabled) is not bool:
            raise KnowledgeError("A boolean policy setting is required.")
        with self.store.transaction() as db:
            db.execute("INSERT INTO kw_policy VALUES(?,?) ON CONFLICT(project) DO UPDATE "
                       "SET automatic=excluded.automatic", (self.store.scope(project), enabled))

    def _row(self, row: tuple) -> Proposal:
        result = Proposal(row[0], row[1] or None, *row[2:4], read_json(row[4]), *row[5:])
        self.store.screen(asdict(result))
        return result

    def inspect(self, id: str, *, project: str | None = None) -> Proposal:
        with self.store.transaction(write=False) as db:
            row = db.execute(SELECT + " WHERE id=? AND project=?",
                             (identifier(id), self.store.scope(project))).fetchone()
            if not row:
                raise KnowledgeError("Proposal unavailable in the selected project.")
            return self._row(row)

    def pending(self, *, project: str | None = None, limit: int = 20) -> list[Proposal]:
        with self.store.transaction(write=False) as db:
            rows = db.execute(SELECT + " WHERE state='pending' AND project=? ORDER BY created,id LIMIT ?",
                              (self.store.scope(project), integer(limit, 50)))
            return [self._row(row) for row in rows]

    @staticmethod
    def _policy(category: str, mode: str, source_type: str, auto_enabled: bool) -> str:
        if mode == "automatic" and not auto_enabled:
            return "disabled"
        if mode == "extract" or source_type in ("model", "interaction", "document", "experiment"):
            return "pending"
        if mode == "explicit" and category in ("memory", "preference", "decision", "question"):
            return "accepted"
        if mode == "automatic" and (category, source_type) in (
            ("preference", "user"), ("observation", "observation")
        ):
            return "accepted"
        return "pending"

    def acquire(self, category: str, text: str, *, project: str | None = None,
                source_id: str | None = None, data: dict | None = None, mode: str = "explicit",
                visibility: str = "private", outcome_id: str | None = None,
                target_id: str | None = None, expected_revision: int | None = None) -> Proposal:
        one_of(category, tuple(CATEGORIES))
        one_of(mode, ("explicit", "automatic", "extract"))
        one_of(visibility, VISIBILITY)
        text, data = string(text), fields(CATEGORIES[category], data)
        self.store.screen([text, data])
        scope = self.store.scope(project)
        with self.store.transaction() as db:
            sr = self.store._source(source_id, project, visibility)
            src_type = self.store.get(source_id, project=project).data["type"] if source_id else "unknown"
            auto = db.execute("SELECT automatic FROM kw_policy WHERE project=?", (scope,)).fetchone()
            state = self._policy(category, mode, src_type, auto == (1,))
            er = self._procedure_inputs(category, project, visibility, outcome_id, target_id, expected_revision)
            values = (scope, category, text, encoded(data), visibility, source_id, sr, outcome_id,
                      er, target_id, expected_revision, mode)
            receipt = digest(values)
            existing = db.execute(SELECT + " WHERE receipt=?", (receipt,)).fetchone()
            if existing:
                return self._row(existing)
            if state == "disabled":
                return Proposal(None, project, category, text, data, visibility, source_id, sr,
                                outcome_id, er, target_id, expected_revision, mode, state, None,
                                "Automatic acquisition is disabled.")
            if state == "pending" and db.execute("SELECT count(*) FROM kw_proposal "
                                                 "WHERE state='pending'").fetchone()[0] >= MAX_PENDING:
                raise KnowledgeError("Pending proposal queue is full.")
            id, now = uuid4().hex, self.store.now()
            db.execute("INSERT INTO kw_proposal VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',NULL,?,?,?,?)",
                       (id, *values, "awaiting operator review", receipt, now, now))
            if state == "accepted":
                return self.review(id, approve=True, reason="accepted by acquisition policy", project=project)
            return self.inspect(id, project=project)

    def _procedure_inputs(self, category, project, visibility, outcome_id, target_id, expected):
        if outcome_id is None and target_id is None and expected is None:
            return None
        if category != "procedure" or (target_id is None) != (expected is None):
            raise KnowledgeError("Invalid procedure references.")
        if target_id is not None:
            target = self.store.get(target_id, project=project)
            if (target.kind != "procedure" or target.revision != integer(expected, 2**31-1)
                    or target.visibility != visibility or target.lifecycle != "current"):
                raise KnowledgeError("Stale or invalid procedure target.")
        if outcome_id is None:
            return None
        ev = self.store.get(outcome_id, project=project)
        if (ev.kind != "evidence" or not ev.source_id or not ev.data.get("outcome")
                or not ev.data.get("conditions") or ev.lifecycle != "current"
                or VISIBILITY.index(ev.visibility) < VISIBILITY.index(visibility)):
            raise KnowledgeError("A scoped, sourced outcome with conditions is required.")
        return ev.revision

    def review(self, id: str, *, approve: bool, reason: str, project: str | None = None) -> Proposal:
        if type(approve) is not bool:
            raise KnowledgeError("An explicit review decision is required.")
        reason = string(reason, 500)
        self.store.screen(reason)
        state = "accepted" if approve else "rejected"
        with self.store.transaction() as db:
            p = self.inspect(id, project=project)
            if p.state == state:
                return p
            if p.state != "pending":
                raise KnowledgeError("Proposal already reviewed.")
            entity = self._apply(p, reason) if approve else None
            db.execute("UPDATE kw_proposal SET entity=?,state=?,reason=?,updated=? WHERE id=?",
                       (entity, state, reason, self.store.now(), id))
            return self.inspect(id, project=project)

    def _apply(self, p: Proposal, reason: str) -> str:
        if self.store._source(p.source, p.project, p.visibility) != p.source_revision:
            raise KnowledgeError("Source changed during review.")
        er = self._procedure_inputs(p.category, p.project, p.visibility, p.outcome, p.target, p.target_revision)
        if er != p.outcome_revision:
            raise KnowledgeError("Outcome changed during review.")
        if p.target:
            entity = self.store.revise(p.target, p.text, project=p.project, data=p.data,
                                       source_id=p.source, expected_revision=p.target_revision, reason=reason)
        else:
            generated = p.source and self.store.get(p.source, project=p.project).data["type"] in ("model", "interaction")
            basis = "inferred" if generated or p.category == "inference" or p.mode == "extract" else "observed"
            entity = self.store.create(CATEGORIES[p.category], p.text, project=p.project, data=p.data,
                                       visibility=p.visibility, source_id=p.source, basis=basis)
        if p.outcome:
            self.graph.link(entity.id, "derived_from", p.outcome, project=p.project, reason=reason)
        return entity.id
