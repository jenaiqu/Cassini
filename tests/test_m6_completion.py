import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

from cassini import background_research as research
from cassini.background import Background
from cassini.background_maintenance import configure, findings
from cassini.mission_work import generate
from cassini.native_startup import native
from cassini.op_contracts import OperationError
from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="M5 grants use private POSIX storage")


def fixture(bg):
    claim = bg.ops.runtime.knowledge.store.create("claim","Synthetic calibration claim",project="atlas")
    work = [{"cap":"math.multiply","args":{"a":6,"b":7}},
            {"cap":"knowledge.evidence","args":{"entity":claim.id}}]
    mission = bg.missions.create("atlas","Check calibration","Two verified receipts",work)["id"]
    grant = bg.missions.authorize("atlas",mission)["id"]
    obj = generate(bg.missions,"atlas",mission,grant,uuid4().hex)["id"]
    return mission,grant,obj,claim


@pytest.fixture
def approved(monkeypatch):
    clock = [10000]
    monkeypatch.setattr("cassini.missions.confirm_terminal",lambda *_:True)
    monkeypatch.setattr(time,"time",lambda:clock[0])
    return clock


def test_research_restarts_and_keeps_prior_receipt_with_changed_evidence(tmp_path, approved):
    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        mission,grant,obj,claim = fixture(bg)
        key = research.start(bg,"atlas",mission,grant,obj)
        fence = bg.start()
        first = bg.tick(fence)
        assert first["result"] == {"value":42}
        bg.release(fence)
    approved[0] += 1
    with Quasar(tmp_path) as rt:
        rt.knowledge.store.revise(claim.id, "Updated fixture", project="atlas",
                                  expected_revision=1, reason="New calibration")
        bg = Background(rt.operations)
        fence = bg.start()
        second = bg.tick(fence)
        assert second["result"]["revision"] == 2
        bg.tick(fence)
        result = research.inspect(bg,"atlas",key)
        assert result["state"] == "completed"
        assert {r["job"] for r in result["checkpoint"]} == {first["id"],second["id"]}
        assert not rt._ledger.totals()


def test_recurring_scan_reopens_preserves_history_and_honors_cancel(tmp_path,approved):
    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        mission,grant,_,claim = fixture(bg)
        configure(bg,"atlas",mission,grant,enabled=True)
        fence = bg.start()
        bg.tick(fence)
        bg.tick(fence)
        assert len(findings(bg,"atlas",mission)) == 1
        bg.release(fence)
    approved[0] += 301
    with Quasar(tmp_path) as rt:
        rt.knowledge.store.revise(claim.id,"Changed evidence",project="atlas",
                                  expected_revision=1,reason="Corrected fixture")
        bg = Background(rt.operations)
        fence = bg.start()
        bg.tick(fence)
        assert [f["revision"] for f in findings(bg,"atlas",mission)] == [2,1]
        configure(bg,"atlas",mission,grant,enabled=False)
        approved[0] += 301
        bg.release(fence)
        bg.tick(bg.start())
        assert [f["revision"] for f in findings(bg,"atlas",mission)] == [2,1]


def test_process_reservation_recovers_after_process_exit(tmp_path,approved):
    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        mission,grant,root,_ = fixture(bg)
        key = research.start(bg,"atlas",mission,grant,root)
        fence = bg.start()
        script = """
import sys
from pathlib import Path
from cassini.background_resources import reserve
with reserve(Path(sys.argv[1]), background=False) as acquired:
    print(acquired, flush=True)
    sys.stdin.readline()
"""
        with subprocess.Popen([sys.executable,"-c",script,str(tmp_path)],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True,
                              cwd=Path(__file__).resolve().parents[1]) as child:
            try:
                assert child.stdout.readline().strip() == "True"
                assert bg.tick(fence) is None
                assert research.inspect(bg,"atlas",key)["schedule"] is None
            finally:
                child.kill()
                child.wait(timeout=10)
        assert bg.tick(fence)["result"] == {"value":42}


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux desktop startup adapter")
def test_native_registration_is_opt_in_idempotent_and_isolated(tmp_path,monkeypatch):
    config = tmp_path/"settings"
    monkeypatch.setenv("XDG_CONFIG_HOME",str(config))
    monkeypatch.setattr("cassini.background.confirm_terminal",lambda *_:True)
    monkeypatch.setattr("cassini.native_startup.confirm_terminal",lambda *_:True)
    with Quasar(tmp_path/"data") as rt:
        bg = Background(rt.operations)
        path = tmp_path/"cassini.toml"
        assert native(bg,path,"startup-status") == {"state":"absent","automatic":False}
        with pytest.raises(OperationError, match="Enable"):
            native(bg,path,"install-startup")
        bg.configure("enable")
        assert native(bg,path,"install-startup") == native(bg,path,"install-startup") == {"state":"registered"}
        entry, = (config/"autostart").glob("*.desktop")
        assert "--automatic" in entry.read_text()
        assert native(bg,path,"remove-startup") == native(bg,path,"remove-startup") == {"state":"absent"}


def test_cancel_research_before_admission(tmp_path,approved):
    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        mission,grant,root,_ = fixture(bg)
        key = research.start(bg,"atlas",mission,grant,root)
        assert research.cancel(bg,"atlas",key)["state"] == "cancelled"
        assert bg.tick(bg.start()) is None
        assert not rt.operations.records(project="atlas")


def test_reclaimed_queued_evidence_job_is_revised_under_current_grant(tmp_path,approved):
    from cassini.background import LEASE_SECONDS
    from cassini.mission_records import inspect

    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        mission,grant,root,claim = fixture(bg)
        session = research.start(bg,"atlas",mission,grant,root)
        worker = bg.start()
        first = bg.tick(worker)
        approved[0] += 1
        _, old = bg._select(worker)
        rt.knowledge.store.revise(claim.id,"Updated evidence",project="atlas",
                                  expected_revision=1,reason="Fixture changed")
        approved[0] += LEASE_SECONDS+1
        replacement = bg.start()
        changed = bg.tick(replacement)
        assert changed["result"]["revision"] == 2 and changed["id"] != old
        assert rt.operations.inspect(old,project="atlas")["state"]=="cancelled"
        assert not rt.operations.records(project="atlas",job=old,view="attempts")
        bg.tick(replacement)
        snapshot = research.inspect(bg,"atlas",session)
        assert snapshot["state"]=="completed"
        assert [row["job"] for row in snapshot["checkpoint"]] == [first["id"],changed["id"]]
        obj = snapshot["checkpoint"][1]["objective"]
        assert inspect(bg.missions,"atlas",mission,"history",obj)[0]["reason"]=="stale_evidence_binding"


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux desktop startup adapter")
def test_native_registration_preserves_conflicting_file(tmp_path,monkeypatch):
    from cassini.native_startup import _registration

    monkeypatch.setenv("XDG_CONFIG_HOME",str(tmp_path/"settings"))
    with Quasar(tmp_path/"data") as rt:
        bg = Background(rt.operations)
        config = tmp_path/"cassini.toml"
        entry,_ = _registration(bg,config)
        entry.parent.mkdir(parents=True)
        entry.write_text("owner-managed entry")
        assert native(bg,config,"startup-status")["state"]=="conflict"
        with pytest.raises(OperationError,match="different startup entry"):
            native(bg,config,"remove-startup")
        assert entry.read_text()=="owner-managed entry"
