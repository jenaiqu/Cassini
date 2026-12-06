import os
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from cassini.mission_followup import discover, repair
from cassini.mission_records import checkpoint, inspect
from cassini.mission_work import add_dependency, advance, cancel, generate
from cassini.missions import Missions
from cassini.op_contracts import OperationError
from cassini.project_decisions import confirm, history
from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Standing grants require private POSIX storage")
PROJECT = "atlas"
MATH = {"cap":"math.multiply","args":{"a":6,"b":7}}


@pytest.fixture
def context(tmp_path, monkeypatch):
    clock = [10000]
    monkeypatch.setattr("cassini.missions.time.time", lambda: clock[0])
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    with Quasar(tmp_path) as rt:
        web = rt.knowledge
        a = web.store.create("claim","Calibration may be incomplete",project=PROJECT)
        b = web.store.create("concept","Background fixture",project=PROJECT)
        web.store.create("question","Foreign issue",project="other")
        scope = [MATH] + [{"cap":"knowledge.evidence","args":{"entity":r.id}} for r in (b,a)]
        service = Missions(rt.operations)
        key = service.create(PROJECT,"Check calibration","Inspect local evidence",scope)["id"]
        grant = service.authorize(PROJECT,key)["id"]
        yield rt, service, key, grant, a, b, clock


def test_discovers_from_graph_and_replans_without_rewriting_completed_receipt(context):
    rt, service, key, grant, a, _, clock = context
    root = generate(service,PROJECT,key,grant,uuid4().hex)["id"]
    prior = advance(service,PROJECT,key,grant,root)
    clock[0] += 1
    req = uuid4().hex
    found = discover(service,PROJECT,key,grant,req)
    assert found["source"]["entity"] == a.id
    assert found["source"]["revision"] == 1
    assert discover(service,PROJECT,key,grant,req)["id"] == found["id"]
    assert discover(service,PROJECT,key,grant,uuid4().hex)["state"] == "no_new_gap"
    child = found["child"]
    rt.knowledge.store.revise(a.id,"Updated hypothesis",project=PROJECT,expected_revision=1,reason="new trial")
    assert repair(service,PROJECT,key,grant,child)["reason"] == "evidence_or_dependency_changed"
    proof = advance(service,PROJECT,key,grant,child)
    assert proof["result"]["revision"] == 2
    assert repair(service,PROJECT,key,grant,child)["state"] == "unchanged"
    assert rt.operations.inspect(prior["id"],project=PROJECT) == prior
    assert [r["version"] for r in inspect(service,PROJECT,key,"history",child)] == [2,1]
    assert not rt._ledger.totals()
    assert rt.knowledge.store.get(a.id,project=PROJECT).status == "observed"


def test_blocked_dependency_is_preserved_then_replanned(context):
    _, service, key, grant, _, _, clock = context
    primary = generate(service,PROJECT,key,grant,uuid4().hex)["id"]
    work = [r for r in inspect(service,PROJECT,key,"progress") if r["parent"] == primary]
    child = discover(service,PROJECT,key,grant,uuid4().hex)["child"]
    add_dependency(service,PROJECT,key,child,work[0]["id"])
    assert repair(service,PROJECT,key,grant,child)["state"] == "blocked"
    assert advance(service,PROJECT,key,grant,primary)["result"]["value"] == 42
    clock[0] += 1
    assert repair(service,PROJECT,key,grant,child)["version"] == 2
    assert advance(service,PROJECT,key,grant,child)["state"] == "completed"


def test_retry_after_verified_no_effect_and_no_retry_after_cancel(context, monkeypatch):
    rt, service, key, grant, _, _, clock = context
    child = discover(service,PROJECT,key,grant,uuid4().hex)["child"]
    from cassini.op_execution import finish
    def fail(*args):
        raise OperationError("fixture")
    monkeypatch.setattr("cassini.operations.finish", fail)
    with pytest.raises(OperationError, match="Attempt failed"):
        advance(service,PROJECT,key,grant,child)
    assert repair(service,PROJECT,key,grant,child)["reason"] == "verified_no_effect"
    monkeypatch.setattr("cassini.operations.finish", finish)
    clock[0] += 1
    cancel(service,PROJECT,key,child)
    with pytest.raises(OperationError, match="active child"):
        repair(service,PROJECT,key,grant,child)
    assert len(rt.operations.records(project=PROJECT)) == 1


def test_decisions_require_consent_and_supersede_single_head(context, monkeypatch, tmp_path):
    _, service, _, _, a, _, _ = context
    refs = [{"id":a.id,"revision":1}]
    monkeypatch.setattr("cassini.project_decisions.confirm_terminal", lambda *_: False)
    with pytest.raises(OperationError, match="declined"):
        confirm(service,PROJECT,"Use fixture","Review original evidence",refs)
    assert history(service,PROJECT) == []
    monkeypatch.setattr("cassini.project_decisions.confirm_terminal", lambda *_: True)
    first = confirm(service,PROJECT,"Use fixture","Review original evidence",refs)["id"]
    gate = threading.Barrier(2)
    monkeypatch.setattr("cassini.project_decisions.confirm_terminal", lambda *_: gate.wait(5) >= 0)
    def successor(i):
        with Quasar(tmp_path) as other:
            try:
                return confirm(Missions(other.operations),PROJECT,f"Decision {i}","Review test",refs,first)
            except OperationError:
                return None
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(successor, (1,2)))
    assert sum(r is not None for r in results) == 1
    latest, old = history(service,PROJECT)
    assert latest["authority"] == "owner_terminal" and latest["previous"] == first
    assert old["superseded_by"] == latest["id"] and old["sources"][0]["id"] == a.id
    assert history(service,"other") == []


def test_decision_preview_checks_revision_changes(context, monkeypatch):
    rt, service, _, _, a, _, _ = context
    def change(*args):
        rt.knowledge.store.revise(a.id,"Changed",project=PROJECT,expected_revision=1,reason="fixture")
        return True
    monkeypatch.setattr("cassini.project_decisions.confirm_terminal", change)
    with pytest.raises(OperationError, match="stale"):
        confirm(service,PROJECT,"Use fixture","Review", [{"id":a.id,"revision":1}])
    assert history(service,PROJECT) == []


def test_discovery_audit_failure_rolls_back_new_objective(context):
    rt, service, key, grant, _, _, _ = context
    with rt.operations.store.transaction() as db:
        db.execute("CREATE TRIGGER reject_discovery BEFORE INSERT ON m5_event "
                   "WHEN NEW.kind='evidence_objective_discovered' BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):
        discover(service,PROJECT,key,grant,uuid4().hex)
    assert inspect(service,PROJECT,key,"progress") == []
    assert not rt.operations.records(project=PROJECT)


def test_process_exit_after_admission_requires_current_grant_and_new_binding(context, tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    rt, service, key, grant, a, _, clock = context
    child = discover(service,PROJECT,key,grant,uuid4().hex)["child"]
    saved = checkpoint(service,PROJECT,key)
    script = """
import os, sys, time
from pathlib import Path
from cassini.runtime import Quasar
from cassini.missions import Missions
from cassini.mission_work import advance
time.time = lambda: 10000
with Quasar(Path(sys.argv[1])) as rt:
    rt.operations.run = lambda *args, **kwargs: os._exit(38)
    advance(Missions(rt.operations), "atlas", *sys.argv[2:])
"""
    result = subprocess.run([sys.executable,"-c",script,str(tmp_path),key,grant,child],
                            cwd=Path(__file__).resolve().parents[1],timeout=10)
    assert result.returncode == 38
    queued = next(r for r in inspect(service,PROJECT,key,"progress") if r["id"] == child)["job"]
    assert rt.operations.inspect(queued,project=PROJECT)["state"] == "queued"
    assert not rt.operations.records(job=queued,view="attempts",project=PROJECT)
    clock[0] += 30*86400
    with Quasar(tmp_path) as restarted:
        recovered = Missions(restarted.operations)
        assert inspect(recovered,PROJECT,key,"restore",saved)["mission"] == key
        with pytest.raises(OperationError, match="inactive"):
            repair(recovered,PROJECT,key,grant,child)
        renewed = recovered.authorize(PROJECT,key,renew=grant)["id"]
        restarted.knowledge.store.revise(a.id,"New source revision",project=PROJECT,
                                         expected_revision=1,reason="fixture")
        assert repair(recovered,PROJECT,key,renewed,child)["reason"] == "stale_evidence_binding"
        assert restarted.operations.inspect(queued,project=PROJECT)["state"] == "cancelled"
        assert advance(recovered,PROJECT,key,renewed,child)["result"]["revision"] == 2


def test_research_gap_drives_bounded_adaptive_dispatch(context):
    from cassini.mission_followup import advance_adaptive
    from cassini.mission_records import retain

    rt, service, key, grant, a, b, _ = context
    primary = generate(service,PROJECT,key,grant,uuid4().hex)["id"]
    rt.knowledge.store.revise(a.id,"Retracted statement",project=PROJECT,expected_revision=1,
                              lifecycle="retracted",reason="fixture")
    # Give the remaining approved concept a qualified research gap.
    research = retain(service,PROJECT,key,primary,"gap","Review the background fixture",
                      [{"id":b.id,"revision":1}])
    # A retired target is ineligible and must not prevent another authorized target from being considered.
    found = discover(service,PROJECT,key,grant,uuid4().hex)
    assert found["source"]["entity"] == b.id and found["source"]["research"] == research
    result = advance_adaptive(service,PROJECT,key,grant,found["child"])
    assert result["receipt"]["state"] == "completed" and result["plan"]["state"] == "unchanged"


def test_counted_synthetic_plan_proposes_without_dispatch(tmp_path, monkeypatch):
    from cassini.config import Config, ProviderConfig, RoleTarget
    from cassini.contracts import ModelResponse, Usage
    from cassini.op_planning import draft

    class Fixture:
        name = "fixture"
        calls = 0

        def complete(self, model, request):
            self.calls += 1
            return ModelResponse(
                '{"v":1,"objective":"Use unapproved operands","steps":['
                '{"id":"s","cap":"math.multiply","version":1,"args":{"a":9,"b":7},"after":[]}]}',
                Usage(10,10), self.name, model,
            )
    provider = Fixture()
    cfg = Config({"fixture":ProviderConfig("fixture","http://127.0.0.1",None)},
                 {"plan":(RoleTarget("fixture","synthetic",4096),)})
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    with Quasar(tmp_path,cfg,provider_factory=lambda *_:provider) as rt:
        service = Missions(rt.operations)
        key = service.create(PROJECT,"Verify arithmetic","One receipt",[MATH])["id"]
        grant = service.authorize(PROJECT,key)["id"]
        plan = draft(rt.operations,uuid4().hex,"Make a fixture",project=PROJECT,model=True)
        with pytest.raises(OperationError,match="approved workload"):
            generate(service,PROJECT,key,grant,uuid4().hex,plan["id"])
        assert provider.calls == 1
        assert not rt.operations.records(project=PROJECT)
        assert inspect(service,PROJECT,key,"progress") == []


def test_concurrent_discovery_has_one_receipt(context, tmp_path):
    _, _, key, grant, _, _, _ = context
    request = uuid4().hex
    def lookup(_):
        with Quasar(tmp_path) as other:
            return discover(Missions(other.operations),PROJECT,key,grant,request)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lookup,range(2)))
    assert results[0]["id"] == results[1]["id"]
    assert sum(not item["replay"] for item in results) == 1


def test_failed_repair_audit_preserves_previous_version(context):
    rt, service, key, grant, a, _, _ = context
    child = discover(service,PROJECT,key,grant,uuid4().hex)["child"]
    rt.knowledge.store.revise(a.id,"Changed basis",project=PROJECT,expected_revision=1,reason="fixture")
    with rt.operations.store.transaction() as db:
        db.execute("CREATE TRIGGER deny_repair BEFORE INSERT ON m5_event WHEN NEW.kind='plan_repaired' "
                   "BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):
        repair(service,PROJECT,key,grant,child)
    assert [r["version"] for r in inspect(service,PROJECT,key,"history",child)] == [1]


def test_graph_capacity_blocks_new_discovery_without_changes(context, monkeypatch):
    rt, service, key, grant, _, _, _ = context
    monkeypatch.setattr("cassini.mission_followup.MAX_OBJECTIVES", 1)
    with pytest.raises(OperationError,match="capacity"):
        discover(service,PROJECT,key,grant,uuid4().hex)
    assert inspect(service,PROJECT,key,"progress") == []
    assert not rt.operations.records(project=PROJECT)


def test_uncertain_attempt_does_not_create_a_retry(context, monkeypatch):
    rt, service, key, grant, _, _, _ = context
    child = discover(service,PROJECT,key,grant,uuid4().hex)["child"]
    def stop_after_claim(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr("cassini.operations.finish", stop_after_claim)
    with pytest.raises(KeyboardInterrupt):
        advance(service,PROJECT,key,grant,child)
    assert repair(service,PROJECT,key,grant,child) == {"state":"reconciliation_required","version":1}
    assert len(rt.operations.records(project=PROJECT)) == 1


def test_extension_initialization_is_transactional_and_fails_closed(context):
    rt, service, key, grant, _, _, _ = context
    with rt.operations.store.transaction() as db:
        db.execute("CREATE TABLE m5_basis(fixture)")
    with pytest.raises(sqlite3.OperationalError):
        discover(service,PROJECT,key,grant,uuid4().hex)
    with rt.operations.store.transaction() as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='m5_extension'").fetchone()
        db.execute("DROP TABLE m5_basis")
    assert discover(service,PROJECT,key,grant,uuid4().hex)["source"]["revision"] == 1
    assert service.inspect(PROJECT,key)["state"] == "active"
