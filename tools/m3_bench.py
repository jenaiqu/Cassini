"""Measure actual web operations on scoped synthetic graphs and disposable SQLite files."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from cassini.brain import SqliteBrain
from cassini.knowledge_context import references
from cassini.knowledge_exchange import export, validate_exchange
from cassini.knowledge_query import KnowledgeQuery, KnowledgeWeb
from cassini.knowledge_store import KnowledgeStore
from cassini.learning import LearningEngine
from tools.m3_runtime_bench import elapsed, environment, measure, rss

TOPICS = ("survey", "circuits", "orchard", "transit", "glacier", "marine", "wetland")
ACTIONS = ("inspect", "replace", "record", "compare", "normalize", "repeat")


def core(web):
    opts = dict(project="atlas", visibility="shareable")
    src = web.store.create("source", "Laboratory report 171", data={"type": "experiment"}, **opts)
    ev = web.store.create("evidence", "Independent bench trial passed", source_id=src.id,
                          data={"conditions": "dry room", "outcome": "success"}, **opts)
    claim = web.store.create("claim", "Anorthite needs a dry bench", source_id=src.id, **opts)
    rival = web.store.create("claim", "Anorthite can use a damp bench", source_id=src.id, **opts)
    web.validate(claim.id, "supported", evidence_id=ev.id, expected_revision=1, reason="lab check", project="atlas")
    web.link(claim.id, "contradicts", rival.id, project="atlas")
    proc = web.store.create("procedure", "Calibrate anorthite fixture", source_id=src.id, data={
        "objective": "Calibrate", "steps": ["align"], "preconditions": ["dry bench"], "inputs": ["sample"],
        "outputs": ["calibration log"], "limitations": ["first batch"], "constraints": [],
    }, **opts)
    hub = web.store.create("concept", "Maintenance schedule hub", **opts)
    for a, b in ((hub, proc), (proc, claim), (claim, hub)):
        web.link(a.id, "related_to", b.id, project="atlas")
    return src, ev, claim, rival, proc, hub


def populate(web, size, hub):
    head = hub
    for begin in range(6, size, 200):
        with web.store.transaction():
            for i in range(begin, min(size, begin+200)):
                topic = TOPICS[i % len(TOPICS)]
                action = ACTIONS[(i // len(TOPICS)) % len(ACTIONS)]
                project = "boreal" if i % 4 == 0 else "atlas"
                text = f"Field maintenance {i}: {action} the {topic} reference equipment."
                item = web.store.create("concept", text, project=project,
                                        visibility="private" if i % 5 == 0 else "reference")
                if i % 3 == 0 and project == "atlas":
                    web.link(head.id, "related_to", item.id, project=project)
                    head = item
                if i % 7 == 0 and project == "atlas" and item.id != head.id:
                    web.link(hub.id, "applies_to", item.id, project=project)


def queries(web, records):
    src, ev, claim, rival, proc, hub = records
    scope = {"project": "atlas"}
    rare, broad = KnowledgeQuery("anorthite", "atlas"), KnowledgeQuery("maintenance", "atlas")
    assert {item.id for item in web.search(rare)} == {claim.id, rival.id, proc.id}
    assert not web.search(KnowledgeQuery("anorthite", "boreal"))
    results = web.walk(hub.id, depth=3, limit=20, **scope)
    assert len(results) <= 20 and len({edge.id for edge in results}) == len(results)
    assert ev.id in [edge["source"] for edge in web.reason(claim.id, "evidence", **scope)["references"]]
    assert "competing claims" in references(web, "anorthite", "atlas", 1000).text
    opts = dict(project="atlas", visibility="shareable")
    return {
        "get": lambda: web.store.get(claim.id, **scope),
        "rare_fts": lambda: web.search(rare),
        "common_fts": lambda: web.search(broad),
        "scoped_filter": lambda: web.search(KnowledgeQuery("", "boreal", "concept", limit=10)),
        "typed_neighbors": lambda: web.walk(hub.id, relation="applies_to", limit=20, **scope),
        "walk": lambda: web.walk(hub.id, depth=3, limit=20, **scope),
        "evidence": lambda: web.reason(claim.id, "evidence", **scope),
        "revisions": lambda: web.store.history(claim.id, **scope),
        "context": lambda: references(web, "anorthite", "atlas", 1000),
        "duplicate": lambda: web.store.create("claim", claim.text, source_id=src.id, **opts),
        "export": lambda: export(web, [src.id, ev.id, claim.id], **scope),
    }


def trace(db, operations):
    out = {}
    for label in ("rare_fts", "typed_neighbors", "walk", "context", "duplicate"):
        statements = []
        db.set_trace_callback(statements.append)
        try:
            operations[label]()
        finally:
            db.set_trace_callback(None)
        primary = [s.strip() for s in statements if s.lstrip().upper().startswith("SELECT")]
        out[label] = {"selects": len(primary), "statements": sum(not s.startswith("--") for s in statements)}
        if label in ("rare_fts", "typed_neighbors", "duplicate"):
            target = next((s for s in primary if "kw_fts MATCH" in s or "FROM kw_edge g" in s
                           or "WHERE receipt=" in s), None)
            if target:
                out[label]["plan"] = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + target)]
    return out


def backlog(web, size):
    engine = LearningEngine(web)
    count = min(1200, max(10, size // 5))
    with web.store.transaction():
        for i in range(count):
            engine.acquire("fact", f"Pending calibration {i}", project="atlas")
    p = engine.acquire("fact", "Pending calibration 0", project="atlas")
    assert len(engine.pending(project="atlas", limit=10)) == 10 and p.state == "pending"
    return {"count": count, "first_page": measure(lambda: engine.pending(project="atlas", limit=10)),
            "duplicate": measure(lambda: engine.acquire("fact", p.text, project="atlas"))}


def churn(web, id):
    with web.store.transaction():
        for i in range(25):
            web.store.revise(id, f"Field maintenance hub revision {i}", project="atlas",
                             expected_revision=i+1, reason="new inspection schedule")
    assert len(web.store.history(id, project="atlas", limit=50)) == 26


def benchmark(path, size):
    with SqliteBrain(path) as brain:
        old = brain.remember("Retain the M2 memory fixture")
        start = perf_counter_ns()
        web = KnowledgeWeb(KnowledgeStore(brain))
        migration = elapsed(start)
        start = perf_counter_ns()
        records = core(web)
        populate(web, size, records[-1])
        seed_ms = elapsed(start)
        operations = queries(web, records)
        timings = {name: measure(fn) for name, fn in operations.items()}
        doc = operations["export"]()
        assert validate_exchange(web, json.dumps(doc)) == doc
        report = dict(size=size, seed_ms=round(seed_ms, 2), migration_ms=round(migration, 2),
                      timings=timings, operations=trace(brain._conn(), operations),
                      stats=web.diagnostics(project="atlas"), backlog=backlog(web, size))
        churn(web, records[-1].id)
        report["recent_history_20"] = measure(lambda: web.store.history(records[-1].id, project="atlas"))
        assert brain.get(old.id) == old
    start = perf_counter_ns()
    with SqliteBrain(path) as brain:
        reopened = KnowledgeWeb(KnowledgeStore(brain))
        assert reopened.store.get(records[-1].id, project="atlas").revision == 26
        assert not brain._conn().execute("PRAGMA foreign_key_check").fetchone()
    report.update(reopen_check_ms=round(elapsed(start), 2), db_bytes=path.stat().st_size, rss=rss())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[100, 1000, 10000])
    args = parser.parse_args()
    if any(n < 100 or n > 100000 for n in args.sizes):
        parser.error("sizes must be from 100 to 100000")
    with TemporaryDirectory() as temporary:
        results = [benchmark(Path(temporary)/f"web-{i}.db", n) for i, n in enumerate(args.sizes)]
    print(json.dumps(dict(environment=environment(), results=results), indent=2))


if __name__ == "__main__":
    main()
