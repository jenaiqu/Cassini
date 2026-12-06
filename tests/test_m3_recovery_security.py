import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from cassini.brain import SqliteBrain
from cassini.knowledge_context import references
from cassini.knowledge_query import KnowledgeQuery
from cassini.knowledge_store import KnowledgeStore
from cassini.knowledge_types import KnowledgeError
from cassini.runtime import Quasar

ROOT = Path(__file__).resolve().parents[1]


def test_process_crash_rolls_back_nested_acquisition_but_retains_prior_commit(tmp_path):
    script = """
import os, sys
from pathlib import Path
from cassini.runtime import Quasar
with Quasar(Path(sys.argv[1])) as rt:
    p = rt.learning.acquire('fact', 'Keep the pending fixture')
    with rt.knowledge.store.transaction():
        rt.learning.review(p.id, approve=True, reason='crash fixture')
        rt.knowledge.store.create('concept', 'Partial record')
        os._exit(23)
"""
    proc = subprocess.run([sys.executable, "-c", script, str(tmp_path)], cwd=ROOT)
    assert proc.returncode == 23
    with Quasar(tmp_path) as runtime:
        p, = runtime.learning.pending()
        assert not p.entity and runtime.knowledge.diagnostics()["entities"] == 0
        approved = runtime.learning.review(p.id, approve=True, reason="resumed")
        assert runtime.knowledge.store.get(approved.entity).text == p.text
        assert runtime.memory._conn().execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_m3_upgrade_failure_preserves_previous_schema_and_m2_notes(tmp_path):
    path = tmp_path / "brain.db"
    with SqliteBrain(path) as brain:
        memory = brain.remember("Earlier installation")
        old = KnowledgeStore(brain)
        item = old.create("claim", "Existing M3 record")
        db = brain._conn()
        db.execute("UPDATE kw_meta SET version=1")
        db.set_authorizer(lambda op, name, *_: sqlite3.SQLITE_DENY
                          if op == sqlite3.SQLITE_CREATE_VIEW and name == "kw_current"
                          else sqlite3.SQLITE_OK)
        with pytest.raises(sqlite3.DatabaseError):
            KnowledgeStore(brain)
        db.set_authorizer(None)
        assert db.execute("SELECT version FROM kw_meta").fetchone() == (1,)
        assert db.execute("SELECT id FROM kw_current").fetchone() == (item.id,)
    with SqliteBrain(path) as brain:
        migrated = KnowledgeStore(brain)
        assert migrated.node_id == old.node_id
        assert migrated.get(item.id) == item and brain.get(memory.id) == memory
        assert brain._conn().execute("SELECT version FROM kw_meta").fetchone() == (2,)


def test_historical_disagreements_and_evidence_source_revision(tmp_path):
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        src = web.store.create("source", "Lab notes", data={"type": "observation"})
        ev = web.store.create("evidence", "Confirmed in lab", source_id=src.id)
        a, b = [web.store.create("claim", name) for name in ("Lab is warm", "Lab is cold")]
        web.validate(a.id, "validated", evidence_id=ev.id, expected_revision=1, reason="checked log")
        link = web.link(a.id, "contradicts", b.id, reason="same time and room")
        web.resolve(link.id, "instruments used different scales")
        web.store.revise(src.id, "Log corrected by owner", expected_revision=1, reason="lab correction")
        assert web.store.get(a.id).status == "observed"
        assert web.validations(a.id)[0]["reason"] == "checked log"
        web.store.revise(a.id, "Lab temperature uncertain", expected_revision=1, reason="check again")
        history = web.relationship_history(a.id, 1)
        audit = next(row for row in history if row["id"] == link.id)
        assert audit["reason"] == "same time and room" and audit["resolution"] and audit["resolved_at"]


def test_hub_walk_work_limit_and_query_plan_for_context(tmp_path):
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        opts = {"project": "atlas", "visibility": "reference"}
        with web.store.transaction():
            hub = web.store.create("concept", "Synthetic generator hub", **opts)
            for i in range(70):
                node = web.store.create("concept", f"Generator module {i}", **opts)
                web.link(hub.id, "related_to", node.id, project="atlas")
        assert len(web.walk(hub.id, project="atlas", depth=4, limit=12)) == 12
        with pytest.raises(KnowledgeError):
            web.walk(hub.id, project="atlas", depth=5)
        db = runtime.memory._conn()
        queries = []
        db.set_trace_callback(queries.append)
        try:
            block = references(web, "Generator", "atlas", 1000)
        finally:
            db.set_trace_callback(None)
        assert block.matched == 6
        assert len([s for s in queries if s.lstrip().upper().startswith("SELECT")]) == 2


def test_optional_context_excludes_hidden_disagreement_and_old_evidence(tmp_path):
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        visible = web.store.create("claim", "Beryl plates are warm", visibility="reference")
        private = web.store.create("claim", "Beryl private material")
        web.link(visible.id, "contradicts", private.id)
        result = references(web, "beryl", None, 1000)
        assert result.included == (visible.id,)
        assert "competing claims" not in result.text and private.id not in result.text
        assert not web.search(KnowledgeQuery("beryl", "different"))


def test_interrupted_extraction_has_no_automatic_redispatch(tmp_path):
    from cassini.config import Config, ProviderConfig, RoleTarget

    class Interrupted:
        name = "fixture"
        calls = 0

        def complete(self, model, request):
            self.calls += 1
            raise KeyboardInterrupt

    mock = Interrupted()
    settings = ProviderConfig("fixture", "http://127.0.0.1", None)
    cfg = Config({"fixture": settings}, {"extract": (RoleTarget("fixture", "mock"),)})
    job = uuid4().hex
    with Quasar(tmp_path, cfg, provider_factory=lambda *_: mock) as runtime:
        with pytest.raises(KeyboardInterrupt):
            runtime.extract("Fixture", request_id=job)
    with Quasar(tmp_path, cfg, provider_factory=lambda *_: mock) as runtime:
        assert runtime.extraction_status(job) == dict(request_id=job, state="started", proposal_ids=[], ledger_errors=0)
        with pytest.raises(KnowledgeError, match="unavailable"):
            runtime.extraction_status(job, project="other")
        with pytest.raises(KnowledgeError, match="interrupted"):
            runtime.extract("Fixture", request_id=job)
        assert not runtime.learning.pending() and mock.calls == 1


def test_query_budget_releases_connection_and_candidate_labels_remain_qualified(tmp_path, monkeypatch):
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        opts = dict(visibility="reference")
        a, b = (web.store.create("claim", text, **opts) for text in ("Quartz vibrates", "Quartz is still"))
        ev_source = web.store.create("source", "Lab", data={"type": "experiment"}, **opts)
        ev = web.store.create("evidence", "First measurement", source_id=ev_source.id, **opts)
        web.validate(a.id, "supported", evidence_id=ev.id, expected_revision=1, reason="confirmed measurement")
        web.link(a.id, "contradicts", b.id, candidate=True)
        before = references(web, "quartz", None, 1000).text
        assert "possible conflict" in before and ev.text in before
        web.store.revise(ev_source.id, "Recalibrated lab", expected_revision=1, reason="incorrect measurement")
        after = references(web, "quartz", None, 1000).text
        assert "supported" not in after and ev.text not in after and "possible conflict" in after
        with monkeypatch.context() as patch:
            patch.setattr("cassini.knowledge_graph.WALK_VM_STEPS", 1)
            with pytest.raises(KnowledgeError, match="work limit"):
                web.walk(a.id)
        assert web.walk(a.id) and web.store.get(a.id).status == "observed"


def test_model_origin_and_similar_records_require_separate_operator_decisions(tmp_path):
    from cassini.acquisition import process

    with Quasar(tmp_path) as runtime:
        web, engine = runtime.knowledge, runtime.learning
        src = web.store.create("source", "Local model", project="a", data={"type": "model"})
        candidate = {"category": "fact", "text": "Quartz fixture calibration"}
        batch = process(engine, json.dumps({"version": 1, "candidates": [candidate, candidate]}), project="a")
        assert len(batch) == 1
        p = engine.acquire("fact", candidate["text"], source_id=src.id, project="a")
        entity = engine.review(p.id, project="a", approve=True, reason="retain hypothesis").entity
        other = web.store.create("claim", "Quartz sample calibration", project="a")
        web.store.create("claim", other.text, project="b")
        assert web.similar(entity, project="a") == [dict(id=other.id, revision=1, text=other.text)]
        assert web.store.get(entity, project="a").status == "inferred"
        assert web.walk(entity, project="a") == []


def test_exchange_rejects_impossible_relations_and_duplicate_logical_edges(tmp_path):
    from copy import deepcopy

    from cassini.knowledge_exchange import export, validate_exchange

    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        a, b = (web.store.create("concept", label, visibility="shareable") for label in ("Dial", "Scale"))
        web.link(a.id, "depends_on", b.id)
        doc = export(web, [a.id, b.id])
        for change in ({"relation": "supports"}, {"relation": "validated_by"}, {"relation": "contradicts"},
                       {"state": "candidate"}, {"state": "resolved"}):
            bad = deepcopy(doc)
            bad["edges"][0].update(change)
            with pytest.raises(KnowledgeError):
                validate_exchange(web, json.dumps(bad))
        for ids in ((a.id, b.id), (b.id, a.id)):
            bad = deepcopy(doc)
            bad["edges"].append(dict(bad["edges"][0], id=uuid4().hex, source=ids[0], target=ids[1]))
            with pytest.raises(KnowledgeError):
                validate_exchange(web, json.dumps(bad))
