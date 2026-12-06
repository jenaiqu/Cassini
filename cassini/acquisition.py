"""Bounded structured extraction, operator-supplied outcomes and consolidation."""
from dataclasses import dataclass

from cassini.knowledge_types import (
    Entity, KnowledgeError, digest, identifier, integer, one_of, read_json, string,
)
from cassini.learning import LearningEngine, Proposal


@dataclass(frozen=True)
class Consolidation:
    keep: str
    retire: str
    keep_revision: int
    retire_revision: int
    exact_content: bool
    applied: bool


def process(engine: LearningEngine, payload: str, *, project: str | None = None,
            reference: str = "operator-supplied input", origin: str = "document",
            visibility: str = "private", source_text: str | None = None) -> list[Proposal]:
    one_of(origin, ("document", "model", "interaction"))
    body = read_json(payload, 32768)
    if (not isinstance(body, dict) or set(body) != {"version", "candidates"}
            or type(body["version"]) is not int or body["version"] != 1):
        raise KnowledgeError("Unsupported extraction format.")
    items = body["candidates"]
    if not isinstance(items, list) or not 1 <= len(items) <= 16:
        raise KnowledgeError("Extraction requires one to sixteen candidates.")
    engine.store.screen(body)
    reference = string(reference, 500)
    if source_text is not None:
        source_text = string(source_text, 4096)
        engine.store.screen(source_text)
    with engine.store.transaction():
        source = engine.store.create("source", reference, project=project, visibility=visibility, data={
            "type": origin, "reference": reference, "fingerprint": digest(source_text or body),
            "method": "model-assisted" if origin == "model" else "structured input",
        })
        proposals = []
        for item in items:
            if (not isinstance(item, dict) or not {"category", "text"} <= item.keys()
                    or item.keys() - {"category", "text", "data"}):
                raise KnowledgeError("Invalid extraction candidate.")
            proposals.append(engine.acquire(item["category"], item["text"], data=item.get("data"),
                                            project=project, mode="extract", source_id=source.id,
                                            visibility=visibility))
        return list({p.id: p for p in proposals}.values())


def record_outcome(engine: LearningEngine, text: str, *, success: bool, conditions: str,
                   lesson: str, source_id: str, cause: str = "", project: str | None = None,
                   visibility: str = "private") -> Entity:
    if type(success) is not bool:
        raise KnowledgeError("An explicit outcome is required.")
    values = {"outcome": "success" if success else "failure", "conditions": string(conditions),
              "lesson": string(lesson)}
    if cause:
        values["cause"] = string(cause)
    return engine.store.create("evidence", text, project=project, visibility=visibility,
                               data=values, source_id=identifier(source_id))


def consolidate(engine: LearningEngine, keep: str, retire: str, *, project: str | None = None,
                expected_keep: int, expected_retire: int, reason: str = "", apply: bool = False
                ) -> Consolidation:
    if type(apply) is not bool or keep == retire:
        raise KnowledgeError("Two distinct records and an explicit decision are required.")
    with engine.store.transaction(write=apply) as db:
        a, b = (engine.store.get(id, project=project) for id in (keep, retire))
        if a.revision != integer(expected_keep, 2**31-1) or b.revision != integer(expected_retire, 2**31-1):
            raise KnowledgeError("Consolidation preview is stale.")
        if a.kind != b.kind or a.visibility != b.visibility or any(x.lifecycle != "current" for x in (a, b)):
            raise KnowledgeError("Only compatible current records may be consolidated.")
        same = (a.text, a.data) == (b.text, b.data)
        if apply:
            reason = string(reason, 500)
            b = engine.store.revise(b.id, b.text, expected_revision=b.revision, reason=reason,
                                    project=project, lifecycle="superseded")
            engine.graph._insert(db, a, "supersedes", b, "declared", reason)
        return Consolidation(a.id, b.id, a.revision, b.revision, same, apply)
