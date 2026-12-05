import io
import json
from copy import deepcopy

import pytest

from cassini.cli import main
from cassini.knowledge_exchange import export, validate_exchange
from cassini.knowledge_types import KnowledgeError
from cassini.runtime import Quasar


def test_owner_selected_exchange_after_restart_and_private_omission(tmp_path):
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        opts = dict(project="atlas", visibility="shareable")
        source = web.store.create("source", "Published fixture", data={"type": "document"}, **opts)
        claim = web.store.create("claim", "The fixture is aluminum", source_id=source.id, **opts)
        public = web.store.create("claim", "Unselected public entry", **opts)
        private = web.store.create("claim", "Private owner observation", project="atlas")
        other = web.store.create("claim", "Other project text", project="other", visibility="shareable")
        web.link(claim.id, "derived_from", source.id, project="atlas")
        for obj in (private, public):
            web.link(claim.id, "related_to", obj.id, project="atlas")
        node = web.store.node_id
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        doc = export(web, [claim.id, source.id], project="atlas")
        assert doc["node"] == node and doc["version"] == 1 and len(doc["edges"]) == 1
        raw = json.dumps(doc)
        for obj in (private, other, public):
            assert obj.id not in raw and obj.text not in raw
        assert validate_exchange(web, raw) == doc
        single = export(web, [claim.id], project="atlas")
        assert single["items"][0]["source"] is None and not single["edges"]
        for ids in ([private.id], [other.id], [claim.id, claim.id]):
            with pytest.raises(KnowledgeError):
                export(web, ids, project="atlas")


def test_exchange_validation_never_imports_or_accepts_authority_fields(tmp_path):
    with Quasar(tmp_path / "from") as runtime:
        a = runtime.knowledge.store.create("source", "Shareable source", visibility="shareable")
        doc = export(runtime.knowledge, [a.id])
    with Quasar(tmp_path / "to") as runtime:
        web = runtime.knowledge
        assert web.store.node_id != doc["node"]
        assert validate_exchange(web, json.dumps(doc)) == doc
        for change in ({"visibility": "private"}, {"revision": True}, {"permissions": "allow"},
                       {"source": {"id": "f" * 32, "revision": 1}},
                       {"data": {"type": "document", "reference": "sk-" + "a" * 32}}):
            invalid = deepcopy(doc)
            invalid["items"][0].update(change)
            with pytest.raises(KnowledgeError):
                validate_exchange(web, json.dumps(invalid))
        assert web.diagnostics()["entities"] == 0


def test_cli_acquisition_review_restart_and_no_inference(tmp_path, capsys, monkeypatch):
    def no_provider(*_):
        pytest.fail("An administrative operation attempted inference.")

    monkeypatch.setattr("cassini.gateway.Gateway.complete", no_provider)
    args = ["--data-dir", str(tmp_path / "data"), "--config", str(tmp_path / "absent.toml"),
            "knowledge", "--project", "atlas"]

    def run(*parts):
        assert main([*args, *parts]) == 0
        return json.loads(capsys.readouterr().out)

    src = run("create", "source", "Build log", "--data", '{"type":"observation"}')
    p = run("acquire", "fact", "Build took two minutes", "--source", src["id"])
    assert run("pending")[0]["id"] == p["id"]
    reviewed = run("review", p["id"], "approve", "--reason", "retain observation")
    entity = run("get", reviewed["entity"])
    assert entity["status"] == "observed"
    assert run("search", "minutes", "--kind", "claim")[0]["id"] == reviewed["entity"]
    assert run("provenance", entity["id"])["source"]["id"] == src["id"]
    assert run("history", entity["id"])[0]["revision"] == 1
    assert run("reason", "gaps", entity["id"])["gaps"][0]["kind"] == "missing evidence"
    assert run("diagnostics")["pending"] == 0
    monkeypatch.setattr("sys.stdin", io.StringIO("not valid json"))
    assert main([*args, "process"]) == 1
    error = capsys.readouterr()
    assert "not valid json" not in error.err and not error.out
    assert main([*args, "export", entity["id"]]) == 1
    assert not capsys.readouterr().out


def test_diagnostics_statement_count_is_independent_of_graph_size(tmp_path):
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        runtime.learning
        db = runtime.memory._conn()
        counts = []
        for size in (1, 120):
            with web.store.transaction():
                for i in range(size):
                    web.store.create("concept", f"Test case {i}")
            sql = []
            db.set_trace_callback(sql.append)
            try:
                assert web.diagnostics()["entities"] == size
            finally:
                db.set_trace_callback(None)
            counts.append(len(sql))
        assert counts[0] == counts[1] <= 10
