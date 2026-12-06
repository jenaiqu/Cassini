import pytest

from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.knowledge_query import KnowledgeQuery
from cassini.knowledge_types import KnowledgeError
from cassini.runtime import Quasar


def test_two_experiments_retain_competing_claims_then_revise_after_restart(tmp_path):
    project = {"project": "atlas"}
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        claims, evidence, sources = [], [], []
        for place, reading in (("cold room", "open"), ("warm room", "closed")):
            source = web.store.create("source", f"Switch log from {place}", data={"type": "experiment"}, **project)
            proposal = runtime.learning.acquire("fact", f"The switch is {reading}", source_id=source.id, **project)
            assert proposal.state == "pending"
            approved = runtime.learning.review(proposal.id, approve=True, reason="retain test observation", **project)
            ev = web.store.create("evidence", f"Meter reads {reading}", data={"conditions": place},
                                  source_id=source.id, **project)
            claim = web.validate(approved.entity, "supported", evidence_id=ev.id, expected_revision=1,
                                 reason="checked the meter log", **project)
            claims.append(claim)
            evidence.append(ev.id)
            sources.append(source.id)
        edge = web.link(claims[0].id, "contradicts", claims[1].id, reason="conditions unresolved", **project)
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        both = web.search(KnowledgeQuery("switch", "atlas", "claim", "supported"))
        assert {r.text for r in both} == {r.text for r in claims}
        for index, item in enumerate(claims):
            assert web.provenance(item.id, **project)["source"]["id"] == sources[index]
            assert web.reason(item.id, "evidence", **project)["references"][0]["source"] == evidence[index]
            conflict, = web.reason(item.id, "conflicts", **project)["references"]
            assert (conflict["id"], conflict["state"]) == (edge.id, "declared")
        web.resolve(edge.id, "The switch depends on temperature", **project)
        updated = web.store.revise(claims[0].id, "The switch is open in the cold room",
                                   expected_revision=1, reason="narrow claim to measured conditions", **project)
        assert updated.status == "observed" and updated.revision == 2
    with Quasar(tmp_path) as runtime:
        web = runtime.knowledge
        assert web.store.get(updated.id, **project) == updated
        previous = web.store.history(updated.id, before=2, **project)[0]
        assert (previous["text"], previous["source_id"]) == (claims[0].text, sources[0])
        assert web.validations(updated.id, **project)[0]["evidence"] == evidence[0]
        old = web.relationship_history(updated.id, 1, **project)
        assert any(e["id"] == edge.id and e["resolution"] for e in old)


def test_credential_shaped_like_an_extraction_id_cannot_enter_accounting(tmp_path):
    secret = "0123456789abcdef" * 2
    provider = ProviderConfig("fixture", "http://127.0.0.1", "FIXTURE_TOKEN")
    cfg = Config({"fixture": provider}, {"extract": (RoleTarget("fixture", "mock"),)}, _env={"FIXTURE_TOKEN": secret})

    class Unused:
        name = "fixture"

        def complete(self, model, request):
            pytest.fail("Protected metadata reached a provider")

    with Quasar(tmp_path, cfg, provider_factory=lambda *_: Unused()) as runtime:
        with pytest.raises(KnowledgeError) as error:
            runtime.extract("Synthetic sample", request_id=secret)
        assert secret not in str(error.value)
        assert not runtime._ledger.totals()
        with pytest.raises(KnowledgeError, match="unavailable"):
            runtime.extraction_status(secret)
