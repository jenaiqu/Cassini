"""Versioned projections of explicitly selected shareable records."""
from dataclasses import asdict

from cassini.knowledge_graph import EDGE_SELECT, RELATIONS, SYMMETRIC, check_relation
from cassini.knowledge_query import KnowledgeWeb
from cassini.knowledge_types import (
    KINDS, LIFECYCLE, STATUS, Edge, KnowledgeError, encoded, fields, identifier, integer,
    one_of, read_json, string,
)

MAX_BYTES = 262144
FORMAT = "quasar-knowledge"
ITEM_KEYS = {"id", "kind", "revision", "text", "data", "source", "reported_status", "lifecycle",
             "visibility", "updated", "origin"}
EDGE_KEYS = {"id", "source", "target", "source_revision", "target_revision", "relation", "state", "reason"}


def _shape(value: object, keys: set[str]) -> None:
    if not isinstance(value, dict) or value.keys() != keys:
        raise KnowledgeError("Invalid exchange fields.")


def _item(value: dict, node: str) -> None:
    _shape(value, ITEM_KEYS)
    identifier(value["id"])
    integer(value["revision"], 2**31-1)
    kind = one_of(value["kind"], KINDS)
    string(value["text"])
    string(value["updated"], 64)
    one_of(value["reported_status"], STATUS)
    one_of(value["lifecycle"], LIFECYCLE)
    if value["visibility"] != "shareable" or value["origin"] != node:
        raise KnowledgeError("Invalid exchange origin or disclosure scope.")
    if not isinstance(value["data"], dict) or fields(kind, value["data"]) != value["data"]:
        raise KnowledgeError("Invalid exchange data.")
    if value["source"] is not None:
        _shape(value["source"], {"id", "revision"})
        identifier(value["source"]["id"])
        integer(value["source"]["revision"], 2**31-1)


def _edge(value: dict, items: dict) -> None:
    _shape(value, EDGE_KEYS)
    identifier(value["id"])
    a, b = identifier(value["source"]), identifier(value["target"])
    relation = one_of(value["relation"], RELATIONS)
    one_of(value["state"], ("candidate", "declared", "resolved"))
    string(value["reason"], 500)
    if (a == b or a not in items or b not in items or
            items[a]["revision"] != integer(value["source_revision"], 2**31-1) or
            items[b]["revision"] != integer(value["target_revision"], 2**31-1)):
        raise KnowledgeError("Missing or inconsistent exchange relationship.")
    if relation in SYMMETRIC and a > b:
        raise KnowledgeError("Invalid symmetric edge ordering.")
    check_relation(relation, items[a]["kind"], items[b]["kind"])
    if (relation not in SYMMETRIC and value["state"] == "candidate" or
            relation != "contradicts" and value["state"] == "resolved"):
        raise KnowledgeError("Invalid exchange relationship semantics.")


def _acyclic(pairs: list[tuple[str, str]]) -> None:
    # A projection contains at most 32 nodes and 64 relationships.
    while pairs:
        targets = {target for _, target in pairs}
        rest = [(a, b) for a, b in pairs if a in targets]
        if len(rest) == len(pairs):
            raise KnowledgeError("Cyclic exchange references.")
        pairs = rest


def _references(records: list, by_id: dict, edges: list) -> None:
    sources = []
    for record in records:
        if (source := record["source"]) is not None:
            target = by_id.get(source["id"])
            if not target or target["kind"] != "source" or target["revision"] != source["revision"]:
                raise KnowledgeError("Missing source snapshot in exchange.")
            sources.append((record["id"], source["id"]))
    _acyclic(sources)
    ids, links = set(), set()
    for edge in edges:
        _edge(edge, by_id)
        key = (edge["source"], edge["relation"], edge["target"])
        if edge["id"] in ids or key in links:
            raise KnowledgeError("Duplicate edge in exchange.")
        ids.add(edge["id"])
        links.add(key)
    for relation in ("depends_on", "supersedes"):
        _acyclic([(a, b) for a, r, b in links if r == relation])


def validate_exchange(web: KnowledgeWeb, raw: str) -> dict:
    doc = read_json(raw, MAX_BYTES)
    _shape(doc, {"format", "version", "node", "items", "edges"})
    if doc["format"] != FORMAT or type(doc["version"]) is not int or doc["version"] != 1:
        raise KnowledgeError("Unsupported exchange format.")
    node = identifier(doc["node"])
    records, edges = doc["items"], doc["edges"]
    if (not isinstance(records, list) or not 1 <= len(records) <= 32
            or not isinstance(edges, list) or len(edges) > 64):
        raise KnowledgeError("Invalid exchange size.")
    web.store.screen(doc)
    by_id = {}
    for record in records:
        _item(record, node)
        if record["id"] in by_id:
            raise KnowledgeError("Duplicate exchange identity.")
        by_id[record["id"]] = record
    _references(records, by_id, edges)
    return doc


def export(web: KnowledgeWeb, ids: list[str], *, project: str | None = None) -> dict:
    if not isinstance(ids, list) or not 1 <= len(ids) <= 32:
        raise KnowledgeError("Select one to 32 distinct records.")
    ids = [identifier(id) for id in ids]
    if len(set(ids)) != len(ids):
        raise KnowledgeError("Select distinct records.")
    with web.store.transaction(write=False) as db:
        selected = {id: web.store.get(id, project=project) for id in sorted(ids)}
        if any(item.visibility != "shareable" for item in selected.values()):
            raise KnowledgeError("Selection contains a record unavailable for exchange.")
        items = []
        for item in selected.values():
            source = selected.get(item.source_id)
            ref = None
            if source and source.revision == item.source_revision:
                ref = dict(id=source.id, revision=source.revision)
            items.append(dict(id=item.id, kind=item.kind, revision=item.revision, text=item.text,
                              data=item.data, origin=item.origin, visibility=item.visibility, source=ref,
                              lifecycle=item.lifecycle, updated=item.updated, reported_status=item.status))
        slots = ",".join("?" for _ in ids)
        rows = db.execute(EDGE_SELECT + f""" JOIN kw_entity a ON a.id=g.source AND a.revision=g.sr
            JOIN kw_entity b ON b.id=g.target AND b.revision=g.tr WHERE g.project=? AND
            g.source IN ({slots}) AND g.target IN ({slots}) ORDER BY g.id LIMIT 65""",
                          (web.store.scope(project), *ids, *ids))
        edges = [asdict(Edge(*row)) for row in rows]
        if len(edges) > 64:
            raise KnowledgeError("Select fewer connected records.")
        payload = dict(format=FORMAT, version=1, node=web.store.node_id, items=items, edges=edges)
        return validate_exchange(web, encoded(payload))
