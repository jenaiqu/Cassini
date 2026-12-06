"""Local identity, revision snapshots and transactional access to brain.db."""
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from uuid import uuid4

from cassini.brain import SqliteBrain
from cassini.brain_rules import clean_project
from cassini.knowledge_schema import migrate
from cassini.knowledge_types import (
    KINDS, LIFECYCLE, STATUS, VISIBILITY, Entity, KnowledgeError, digest, encoded, fields,
    identifier, integer, one_of, read_json, screened, string,
)


class KnowledgeStore:
    def __init__(self, brain: SqliteBrain, contains_key: Callable[[str], bool] | None = None):
        self._brain = brain
        self._contains_key = contains_key or (lambda _: False)
        with brain._lock:
            brain._conn().execute("PRAGMA foreign_keys=ON")
            with self.transaction() as db:
                self.node_id = identifier(migrate(db))

    @contextmanager
    def transaction(self, *, write: bool = True) -> Iterator[sqlite3.Connection]:
        with self._brain._lock:
            db = self._brain._conn()
            nested = db.in_transaction
            if nested and not write:
                yield db
                return
            db.execute("SAVEPOINT kw_nested" if nested else ("BEGIN IMMEDIATE" if write else "BEGIN"))
            try:
                yield db
                db.execute("RELEASE kw_nested" if nested else "COMMIT")
            except BaseException:
                if nested:
                    db.execute("ROLLBACK TO kw_nested")
                    db.execute("RELEASE kw_nested")
                elif db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def now(self) -> str:
        return self._brain._now()

    def screen(self, value: object) -> None:
        screened(value, self._contains_key)

    def scope(self, project: str | None) -> str:
        self.screen(project)
        scope = clean_project(project) or ""
        self.screen(scope)
        return scope

    def entity(self, row: tuple) -> Entity:
        item = Entity(*row[:2], row[2] or None, *row[3:7], read_json(row[7]), *row[8:])
        one_of(item.kind, KINDS)
        one_of(item.visibility, VISIBILITY)
        one_of(item.status, STATUS)
        one_of(item.lifecycle, LIFECYCLE)
        if not isinstance(item.data, dict) or fields(item.kind, item.data) != item.data:
            raise KnowledgeError("Invalid stored knowledge fields.")
        self.screen(asdict(item))
        return item

    def get(self, id: str, *, project: str | None = None) -> Entity:
        with self.transaction(write=False) as db:
            row = db.execute("SELECT * FROM kw_current WHERE id=? AND project=?",
                             (identifier(id), self.scope(project))).fetchone()
            if row is None:
                raise KnowledgeError("Record unavailable in the selected project.")
            return self.entity(row)

    def _source(self, source_id: str | None, project: str | None, visibility: str) -> int | None:
        if source_id is None:
            return None
        source = self.get(source_id, project=project)
        if source.kind != "source" or source.lifecycle != "current":
            raise KnowledgeError("An active source is required.")
        if VISIBILITY.index(source.visibility) < VISIBILITY.index(visibility):
            raise KnowledgeError("Source disclosure scope is narrower than the record.")
        return source.revision

    def create(
        self, kind: str, text: str, *, project: str | None = None, visibility: str = "private",
        data: dict | None = None, source_id: str | None = None, basis: str = "observed",
    ) -> Entity:
        kind = one_of(kind, KINDS)
        visibility = one_of(visibility, VISIBILITY)
        basis = one_of(basis, ("observed", "inferred"))
        text = string(text)
        data = fields(kind, data)
        self.screen([text, data])
        scope = self.scope(project)
        with self.transaction() as db:
            sr = self._source(source_id, project, visibility)
            receipt = digest([kind, text, scope, visibility, data, source_id, sr, basis])
            row = db.execute("SELECT id FROM kw_entity WHERE receipt=?", (receipt,)).fetchone()
            if row is not None:
                return self.get(row[0], project=project)
            id, now = uuid4().hex, self.now()
            db.execute("INSERT INTO kw_entity VALUES(?,?,?,?,?,?,1,?)",
                       (id, kind, scope, visibility, self.node_id, now, receipt))
            db.execute("INSERT INTO kw_revision VALUES(?,1,?,?,?,?,?,'current','created',?)",
                       (id, text, encoded(data), source_id, sr, basis, now))
            db.execute("INSERT INTO kw_fts(rowid,text) SELECT rowid,? FROM kw_entity WHERE id=?",
                       (text, id))
            return self.get(id, project=project)

    def revise(
        self, id: str, text: str, *, expected_revision: int, reason: str, project: str | None = None,
        data: dict | None = None, source_id: str | None = None, lifecycle: str = "current",
    ) -> Entity:
        integer(expected_revision, 2**31-1)
        reason, text = string(reason, 500), string(text)
        one_of(lifecycle, LIFECYCLE)
        with self.transaction() as db:
            old = self.get(id, project=project)
            new_data = old.data if data is None else fields(old.kind, data)
            self.screen([reason, text, new_data])
            source = old.source_id if source_id is None else source_id
            sr = old.source_revision if source_id is None else self._source(source, project, old.visibility)
            same = (text, new_data, source, sr, lifecycle) == (
                old.text, old.data, old.source_id, old.source_revision, old.lifecycle)
            if same and (expected_revision == old.revision or (
                expected_revision + 1 == old.revision and reason == old.reason
            )):
                return old
            if expected_revision != old.revision or old.lifecycle != "current":
                raise KnowledgeError("The requested revision is stale or inactive.")
            basis = db.execute("SELECT basis FROM kw_revision WHERE entity=? AND seq=?",
                               (id, old.revision)).fetchone()[0]
            seq = old.revision + 1
            db.execute("INSERT INTO kw_revision VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (id, seq, text, encoded(new_data), source, sr, basis, lifecycle, reason, self.now()))
            db.execute("UPDATE kw_entity SET revision=? WHERE id=?", (seq, id))
            db.execute("UPDATE kw_fts SET text=? WHERE rowid=(SELECT rowid FROM kw_entity WHERE id=?)",
                       (text, id))
            return self.get(id, project=project)

    def history(self, id: str, *, project: str | None = None, limit: int = 20,
                before: int | None = None) -> list[dict]:
        limit = integer(limit, 50)
        boundary = 2**31 if before is None else integer(before, 2**31)
        with self.transaction(write=False) as db:
            self.get(id, project=project)
            cursor = db.execute("""SELECT seq,text,data,source_id,source_revision,basis,lifecycle,
                reason,at FROM kw_revision WHERE entity=? AND seq<? ORDER BY seq DESC LIMIT ?""",
                                (id, boundary, limit))
            result = []
            for seq, text, data, source, sr, basis, life, reason, at in cursor:
                result.append(dict(revision=seq, text=text, data=read_json(data), source_id=source,
                                   source_revision=sr, basis=basis, lifecycle=life, reason=reason, at=at))
            self.screen(result)
            return result
