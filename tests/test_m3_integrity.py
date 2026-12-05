import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from cassini.brain import SqliteBrain
from cassini.knowledge_graph import KnowledgeGraph
from cassini.knowledge_store import KnowledgeStore
from cassini.knowledge_types import KnowledgeError


def test_legacy_upgrade_atomic_recovery_and_node_identity(tmp_path):
    path = tmp_path / "brain.db"
    with SqliteBrain(path) as brain:
        memory = brain.remember("Keep the old pin", pinned=True)
        db = brain._conn()
        db.set_authorizer(lambda action, name, *_: sqlite3.SQLITE_DENY
                          if action == sqlite3.SQLITE_CREATE_TABLE and name == "kw_edge"
                          else sqlite3.SQLITE_OK)
        with pytest.raises(sqlite3.DatabaseError):
            KnowledgeStore(brain)
        db.set_authorizer(None)
        assert not db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'kw_%'").fetchall()
        assert brain.get(memory.id) == memory
        store = KnowledgeStore(brain)
        src = store.create("source", "Log book", data={"type": "document", "reference": "page 6"})
        claim = store.create("claim", "Trial runs on glass", source_id=src.id)
        assert store.create("claim", claim.text, source_id=src.id) == claim
    with SqliteBrain(path) as brain:
        again = KnowledgeStore(brain)
        assert again.node_id == store.node_id and again.get(claim.id).source_revision == 1
        assert again.get(src.id).data["reference"] == "page 6"
        assert brain.get(memory.id) == memory
        assert not brain._conn().execute("PRAGMA foreign_key_check").fetchall()
        brain._conn().execute("UPDATE kw_meta SET version=99")
        with pytest.raises(KnowledgeError, match="schema"):
            KnowledgeStore(brain)
        assert brain._conn().execute("SELECT version FROM kw_meta").fetchone() == (99,)


def test_atomic_batch_and_scope_reject_partial_graph(tmp_path):
    with SqliteBrain(tmp_path / "db") as brain:
        store = KnowledgeStore(brain)
        graph = KnowledgeGraph(store)
        a = store.create("claim", "Scoped", project="alpha")
        b = store.create("claim", "Secret other record", project="beta")
        with pytest.raises(KnowledgeError, match="unavailable"):
            with store.transaction():
                store.create("concept", "Partial record", project="alpha")
                graph.link(a.id, "related_to", b.id, project="alpha")
        assert brain._conn().execute("SELECT count(*) FROM kw_entity").fetchone() == (2,)
        assert graph.walk(a.id, project="alpha") == []
        with pytest.raises(KnowledgeError):
            store.get(a.id)
        with store.transaction() as db:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("INSERT INTO kw_edge VALUES('x','alpha',?,'related_to',?,1,1,'declared','r')",
                           (a.id, b.id))


def test_validation_conflict_resolution_and_historical_evidence(tmp_path):
    with SqliteBrain(tmp_path / "db") as brain:
        store = KnowledgeStore(brain)
        graph = KnowledgeGraph(store)
        src = store.create("source", "lab notebook", data={"type": "experiment"})
        ev = store.create("evidence", "pinned mirror passed", source_id=src.id,
                          data={"outcome": "success", "conditions": "dark lab"})
        a, b = (store.create("claim", text) for text in ("mirror holds", "mirror slipped"))
        link = graph.link(a.id, "contradicts", b.id, candidate=True)
        assert graph.link(b.id, "contradicts", a.id, candidate=True) == link
        assert graph.validate(a.id, "supported", evidence_id=ev.id, expected_revision=1,
                              reason="operator inspected record").status == "supported"
        with pytest.raises(KnowledgeError, match="conflict"):
            graph.validate(a.id, "validated", evidence_id=ev.id, expected_revision=1, reason="checked")
        graph.resolve(link.id, "different mounting fixtures")
        assert graph.validate(a.id, "demonstrated", evidence_id=ev.id, expected_revision=1,
                              reason="operator repeated trial").status == "demonstrated"
        new = store.revise(a.id, "mirror holds in lab", expected_revision=1, reason="specify fixture")
        assert new.status == "observed" and new.revision == 2
        assert store.revise(a.id, new.text, expected_revision=1, reason=new.reason) == new
        assert [r["text"] for r in store.history(a.id)] == [new.text, a.text]
        assert graph.validations(a.id)[0]["evidence"] == ev.id
        assert graph.walk(a.id) == []
        assert store.revise(b.id, b.text, expected_revision=1, reason="retired",
                            lifecycle="superseded").lifecycle == "superseded"


def test_dependency_cycle_and_private_neighbors(tmp_path):
    with SqliteBrain(tmp_path / "db") as brain:
        store = KnowledgeStore(brain)
        graph = KnowledgeGraph(store)
        a, b, c = [store.create("concept", name, visibility=vis) for name, vis in
                   [("public a", "reference"), ("private b", "private"), ("public c", "shareable")]]
        graph.link(a.id, "depends_on", b.id)
        graph.link(b.id, "depends_on", c.id)
        with pytest.raises(KnowledgeError, match="Cyclic"):
            graph.link(c.id, "depends_on", a.id)
        assert len(graph.walk(a.id, depth=3)) == 2
        assert graph.walk(a.id, depth=3, for_context=True) == []
        with pytest.raises(KnowledgeError):
            graph.walk(b.id, for_context=True)
        with pytest.raises(KnowledgeError):
            store.create("evidence", "visible", visibility="shareable",
                         source_id=store.create("source", "private notes").id)


def test_concurrent_duplicate_and_stale_writers(tmp_path):
    path = tmp_path / "db"
    with SqliteBrain(path) as first, SqliteBrain(path) as second:
        stores = [KnowledgeStore(brain) for brain in (first, second)]
        with ThreadPoolExecutor(2) as pool:
            records = list(pool.map(lambda s: s.create("claim", "same"), stores))
            assert records[0] == records[1]

            def revise(index):
                try:
                    return stores[index].revise(records[0].id, f"Version {index}",
                                                expected_revision=1, reason="correction").revision
                except KnowledgeError:
                    return "stale"

            assert set(pool.map(revise, (0, 1))) == {2, "stale"}
        assert len(stores[0].history(records[0].id)) == 2


def test_known_and_pattern_credentials_are_screened_after_rotation(tmp_path):
    with SqliteBrain(tmp_path / "db") as brain:
        s = KnowledgeStore(brain)
        item = s.create("source", "reference", data={"reference": "before-rotation"})
        checked = KnowledgeStore(brain, lambda value: "before-rotation" in value)
        with pytest.raises(KnowledgeError) as error:
            checked.get(item.id)
        assert "before-rotation" not in str(error.value)
        for text in ("sk-" + "a" * 32, "before-rotation"):
            with pytest.raises(KnowledgeError):
                checked.create("source", "fixture", data={"excerpt": text})
