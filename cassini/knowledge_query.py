"""Scoped full-text retrieval and explanations of explicit graph facts."""
from dataclasses import asdict, dataclass

from cassini.brain_rules import query_words
from cassini.knowledge_graph import KnowledgeGraph
from cassini.knowledge_schema import CURRENT, CURRENT_COLUMNS, CURRENT_FROM
from cassini.knowledge_types import (
    KINDS, LIFECYCLE, STATUS, Entity, KnowledgeError, integer, one_of, read_json,
)


@dataclass(frozen=True)
class KnowledgeQuery:
    text: str = ""
    project: str | None = None
    kind: str | None = None
    status: str | None = None
    lifecycle: str = "current"
    limit: int = 10


class KnowledgeWeb(KnowledgeGraph):
    def search(self, query: KnowledgeQuery, *, for_context: bool = False) -> list[Entity]:
        limit = integer(query.limit, 50)
        if not isinstance(query.text, str) or len(query.text) > 4096:
            raise KnowledgeError("Invalid knowledge query.")
        self.store.screen(query.text)
        args = [self.store.scope(query.project), one_of(query.lifecycle, LIFECYCLE)]
        where = ["e.project=?", "r.lifecycle=?"]
        for col, value, choices in (("kind", query.kind, KINDS), ("status", query.status, STATUS)):
            if value is not None:
                where.append(f"{col}=?")
                args.append(one_of(value, choices))
        if for_context:
            where.append("e.visibility!='private' AND r.lifecycle='current'")
        sql, order = CURRENT, "e.id"
        if query.text:
            words = query_words(query.text)[:16]
            if not words:
                return []
            sql += " JOIN kw_fts ON kw_fts.rowid=e.rowid"
            where.append("kw_fts MATCH ?")
            args.append(" OR ".join(f'"{word}"' for word in words))
            order = "bm25(kw_fts), e.id"
        args.append(limit)
        predicate = " AND ".join(where)
        if query.text and query.status is None:
            sql = f"""SELECT {CURRENT_COLUMNS} {CURRENT_FROM}
                JOIN (SELECT e.rowid AS key,bm25(kw_fts) AS score {CURRENT_FROM}
                      JOIN kw_fts ON kw_fts.rowid=e.rowid WHERE {predicate}
                      ORDER BY score,e.id LIMIT ?) AS ranked ON ranked.key=e.rowid
                ORDER BY ranked.score,e.id"""
        else:
            sql = f"{sql} WHERE {predicate} ORDER BY {order} LIMIT ?"
        with self.store.transaction(write=False) as db:
            rows = db.execute(sql, args)
            return [self.store.entity(row) for row in rows]

    def similar(self, id: str, *, project: str | None = None, limit: int = 10) -> list[dict]:
        """Suggest lexical matches for operator review without writing a relationship."""
        integer(limit, 20)
        with self.store.transaction(write=False):
            item = self.store.get(id, project=project)
            hits = self.search(KnowledgeQuery(item.text, project, item.kind, limit=limit + 1))
            return [dict(id=hit.id, revision=hit.revision, text=hit.text)
                    for hit in hits if hit.id != id][:limit]

    def provenance(self, id: str, *, project: str | None = None) -> dict:
        with self.store.transaction(write=False) as db:
            item = self.store.get(id, project=project)
            result = {"entity": id, "revision": item.revision, "origin": item.origin, "source": None}
            if item.source_id:
                row = db.execute("""SELECT r.text,r.data,r.at FROM kw_revision r JOIN kw_entity e
                    ON e.id=r.entity WHERE e.project=? AND r.entity=? AND r.seq=?""",
                                 (self.store.scope(project), item.source_id, item.source_revision)).fetchone()
                if row is None:
                    raise KnowledgeError("Missing source snapshot.")
                result["source"] = dict(id=item.source_id, revision=item.source_revision, text=row[0],
                                        data=read_json(row[1]), at=row[2])
            self.store.screen(result)
            return result

    def reason(self, id: str, operation: str, *, project: str | None = None,
               limit: int = 20, for_context: bool = False) -> dict:
        one_of(operation, ("current", "evidence", "conflicts", "dependencies", "gaps"))
        integer(limit, 50)
        with self.store.transaction(write=False):
            item = self.store.get(id, project=project)
            if for_context and item.visibility == "private":
                raise KnowledgeError("Record unavailable for context.")
            result = dict(entity=id, revision=item.revision, operation=operation)
            if operation == "current":
                return dict(result, status=item.status, lifecycle=item.lifecycle)
            if operation == "gaps":
                return dict(result, gaps=self._gaps(item, limit, for_context))
            relation, direction = {"evidence": ("supports", "in"), "conflicts": ("contradicts", "both"),
                                   "dependencies": ("depends_on", "out")}[operation]
            edges = self.walk(id, project=project, relation=relation, direction=direction,
                              limit=limit, for_context=for_context)
            return dict(result, conclusion="recorded" if edges else "insufficient evidence",
                        references=[asdict(edge) for edge in edges])

    def _gaps(self, item: Entity, limit: int, for_context: bool) -> list[dict]:
        options = dict(project=item.project, limit=limit, for_context=for_context)
        gaps = []
        if item.kind == "question":
            gaps.append(dict(kind=item.data.get("gap", "unanswered question"), record=item.id))
        if item.kind in ("claim", "hypothesis", "procedure") and not self.walk(
            item.id, relation="supports", direction="in", **options
        ):
            gaps.append(dict(kind="missing evidence", record=item.id))
        if item.kind == "procedure" and not item.data["outputs"]:
            gaps.append(dict(kind="unspecified procedure output", record=item.id))
        for edge in self.walk(item.id, relation="contradicts", **options):
            if edge.state != "resolved":
                gaps.append(dict(kind="unresolved contradiction", edge=edge.id))
        for edge in self.walk(item.id, relation="depends_on", direction="out", **options):
            if self.store.get(edge.target, project=item.project).kind == "question":
                gaps.append(dict(kind="open prerequisite", record=edge.target, edge=edge.id))
        return gaps[:limit]

    def diagnostics(self, *, project: str | None = None) -> dict:
        scope = self.store.scope(project)
        with self.store.transaction(write=False) as db:
            kinds = dict(db.execute("SELECT kind,count(*) FROM kw_entity WHERE project=? GROUP BY kind",
                                    (scope,)))
            statuses = dict(db.execute("SELECT status,count(*) FROM kw_current WHERE project=? GROUP BY status",
                                       (scope,)))
            edges = db.execute("SELECT count(*) FROM kw_edge WHERE project=?", (scope,)).fetchone()[0]
            pending = 0
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='kw_proposal'").fetchone():
                pending = db.execute("SELECT count(*) FROM kw_proposal WHERE project=? AND state='pending'",
                                     (scope,)).fetchone()[0]
            return dict(schema=2, entities=sum(kinds.values()), kinds=kinds, statuses=statuses,
                        relationships_including_history=edges, pending=pending)
