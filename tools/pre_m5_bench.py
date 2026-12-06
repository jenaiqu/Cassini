"""Paired measurements using identical synthetic databases and result checks."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cassini.brain import SqliteBrain
from cassini.conversations import ConversationStore
from cassini.knowledge_query import KnowledgeQuery, KnowledgeWeb
from cassini.knowledge_schema import CURRENT
from cassini.knowledge_store import KnowledgeStore
from tools.m3_bench import core, populate
from tools.m3_runtime_bench import environment, measure


def web_queries(path: Path, count: int) -> dict:
    with SqliteBrain(path) as brain:
        web = KnowledgeWeb(KnowledgeStore(brain))
        hub = core(web)[-1]
        populate(web, count, hub)
        return {term: compare_search(web, term) for term in ("maintenance", "anorthite", "maintenance marine")}


def compare_search(web: KnowledgeWeb, terms: str) -> dict:
    match = " OR ".join(f'"{word}"' for word in terms.split())
    original = CURRENT + (" JOIN kw_fts ON kw_fts.rowid=e.rowid WHERE e.project=? AND r.lifecycle='current' "
                          "AND kw_fts MATCH ? ORDER BY bm25(kw_fts),e.id LIMIT ?")
    params = ("atlas", match, 10)
    def previous():
        with web.store.transaction(write=False) as db:
            return [web.store.entity(row) for row in db.execute(original, params)]

    def current():
        return web.search(KnowledgeQuery(terms, "atlas"))

    assert current() == previous()
    first, second = measure(previous), measure(current)
    last, middle = measure(current), measure(previous)
    return dict(baseline=[first, middle], current=[second, last])


def listings(path: Path, count: int) -> dict:
    with ConversationStore(path) as store:
        for i in range(count):
            conversation = store.create("atlas" if i % 2 else None)
            turn = store.start(conversation.id, "synthetic fixture")
            store.finish(conversation.id, turn, reply="synthetic response")

        def previous():
            return [store.get(item) for item in store._log.tasks()]

        assert store.conversations() == previous()
        return dict(baseline=measure(previous), current=measure(store.conversations))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entities", type=int, choices=(1000, 10000, 100000), default=10000)
    count = parser.parse_args().entities
    with TemporaryDirectory() as directory:
        root = Path(directory)
        report = dict(host=environment(), entities=count, conversations=1000,
                      web=web_queries(root / "brain.db", count),
                      listing=listings(root / "conversations.db", 1000))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
