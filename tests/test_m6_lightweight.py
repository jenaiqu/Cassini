"""Focused recovery, telemetry and scoped maintenance tests."""
import os
import sqlite3
from uuid import uuid4

import pytest

from cassini.background import Background
from cassini.mission_records import inspect
from cassini.mission_work import generate
from cassini.runtime import Quasar


@pytest.fixture
def clock(monkeypatch):
    now = [10000]
    monkeypatch.setattr("cassini.background.time.time", lambda: now[0])
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    monkeypatch.setattr("cassini.background.resource_ready", lambda _: True)
    return now


def setup(bg, entries=None):
    scope = entries or [{"cap": "math.multiply", "args": {"a": 6, "b": 7}}]
    mission = bg.missions.create("atlas", "Synthetic research", "Verify receipts", scope)["id"]
    grant = bg.missions.authorize("atlas", mission)["id"]
    root = generate(bg.missions, "atlas", mission, grant, uuid4().hex)["id"]
    child = next(row["id"] for row in inspect(bg.missions, "atlas", mission, "progress") if row["parent"] == root)
    return mission, grant, child


def busy(*_args, **_kwargs):
    error = sqlite3.OperationalError("test fixture")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
    raise error


@pytest.mark.skipif(os.name != "posix", reason="Standing grants use private POSIX storage")
def test_recovery_budget_backoff_and_restart(tmp_path, monkeypatch, clock):
    monkeypatch.setattr("cassini.operations.finish", busy)
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        mission, grant, child = setup(bg)
        task = bg.enqueue("atlas", mission, grant, child)
        old = bg.start()
        assert bg.tick(old) is None
        row = bg.inspect("atlas", task)
        assert (row["state"], row["remaining"], row["due"]) == ("ready", 1, 10005)
        assert bg.tick(old) is None
        assert len(runtime.operations.records(project="atlas")) == 1
        bg.release(old)

    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        fence = bg.start()
        clock[0] = 10005
        assert bg.tick(fence) is None
        row = bg.inspect("atlas", task)
        assert (row["state"], row["remaining"], row["due"]) == ("ready", 0, 10015)
        clock[0] = 10015
        assert bg.tick(fence) is None
        assert bg.inspect("atlas", task)["state"] == "recovery_exhausted"
        clock[0] += 20
        assert bg.tick(fence) is None
        jobs = runtime.operations.records(project="atlas")
        assert len(jobs) == 3 and all(row["state"] == "failed" for row in jobs)
        for job in jobs:
            attempts = runtime.operations.records(view="attempts", job=job["id"], project="atlas")
            assert [row["disposition"] for row in attempts] == ["no_effect"]


@pytest.mark.skipif(os.name != "posix", reason="Standing grants use private POSIX storage")
@pytest.mark.parametrize("authority", ["revoked", "suspended"])
def test_recovery_revalidates_authority(tmp_path, monkeypatch, clock, authority):
    monkeypatch.setattr("cassini.operations.finish", busy)
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        mission, grant, child = setup(bg)
        task = bg.enqueue("atlas", mission, grant, child)
        fence = bg.start()
        assert bg.tick(fence) is None
        if authority == "revoked":
            bg.missions.revoke("atlas", mission, grant)
        else:
            bg.missions.set_state("atlas", mission, authority)
        clock[0] += 5
        assert bg.tick(fence) is None
        assert bg.inspect("atlas", task)["reason"] == "admission_rejected"
        assert len(runtime.operations.records(project="atlas")) == 1


@pytest.mark.skipif(os.name != "posix", reason="Standing grants use private POSIX storage")
def test_retry_resumes_a_queued_job_without_creating_second_attempt(tmp_path, monkeypatch, clock):
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        mission, grant, child = setup(bg)
        task = bg.enqueue("atlas", mission, grant, child)
        fence = bg.start()
        with monkeypatch.context() as patch:
            patch.setattr(runtime.operations, "run", busy)
            assert bg.tick(fence) is None
        row = bg.inspect("atlas", task)
        assert row["state"] == "ready" and row["remaining"] == 1
        assert runtime.operations.records(job=row["job"], view="attempts", project="atlas") == []
        clock[0] = row["due"]
        assert bg.tick(fence)["id"] == row["job"]
        assert len(runtime.operations.records(project="atlas")) == 1


@pytest.mark.parametrize("change", [
    {"cpu_percent": None}, {"cpu_percent": 95}, {"available_memory": None},
    {"available_memory": 255 * 1024**2}, {"available_disk": None}, {"available_disk": 63 * 1024**2},
    {"started_at": 10-6}, {"started_at": 11},
])
def test_required_telemetry_needs_fresh_measurements(tmp_path, monkeypatch, change):
    from cassini.background_resources import MIB, Telemetry, resource_ready

    values = dict(started_at=10, cpu_percent=30, available_memory=512*MIB, available_disk=128*MIB)
    monkeypatch.setattr("cassini.background_resources.time.monotonic", lambda: 10)
    monkeypatch.setattr("cassini.background_resources.sample_telemetry", lambda _: Telemetry(**(values | change)))
    assert not resource_ready(tmp_path/"conversations.db")
    monkeypatch.setattr("cassini.background_resources.sample_telemetry", lambda _: Telemetry(**values))
    assert resource_ready(tmp_path/"conversations.db")


def test_cpu_sampler_measures_counter_deltas_and_rejects_reset(monkeypatch):
    from cassini.background_resources import _cpu_percent

    monkeypatch.setattr("cassini.background_resources.time.sleep", lambda _: None)
    for values, expected in [(((100, 80), (120, 90)), 50.0), (((100, 80), (10, 5)), None)]:
        samples = iter(values)
        monkeypatch.setattr("cassini.background_resources._cpu_counters", lambda: next(samples))
        assert _cpu_percent() == expected


@pytest.mark.skipif(os.name != "posix", reason="Standing grants use private POSIX storage")
def test_telemetry_backpressure_keeps_schedule_and_grant_intact(tmp_path, monkeypatch):
    from cassini.background_resources import MIB, Telemetry

    measured = [None]
    monkeypatch.setattr("cassini.background_resources.time.monotonic", lambda: 100)
    monkeypatch.setattr("cassini.background_resources.sample_telemetry",
                        lambda _: Telemetry(100, measured[0], 512*MIB, 128*MIB))
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        mission, grant, child = setup(bg)
        task = bg.enqueue("atlas", mission, grant, child)
        fence = bg.start()
        assert bg.tick(fence) is None
        assert bg.inspect("atlas", task)["state"] == "ready"
        assert runtime.operations.records(project="atlas") == []
        measured[0] = 20
        assert bg.tick(fence)["result"] == {"value": 42}


@pytest.mark.skipif(os.name != "posix", reason="Standing grants use private POSIX storage")
def test_scoped_diagnostics_preserve_findings_and_resume_after_restart(tmp_path, clock):
    from contextlib import closing

    from cassini.background_maintenance import findings, scan

    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        web = runtime.knowledge
        source = web.store.create("source", "Synthetic source", project="atlas")
        first = web.store.create("claim", "A sample claim", project="atlas", source_id=source.id)
        second = web.store.create("claim", "A SAMPLE CLAIM", project="atlas")
        outsider = web.store.create("claim", "a sample Claim", project="atlas")
        web.store.create("claim", "A SAMPLE CLAIM", project="another-project")
        edge = web.link(first.id, "related_to", outsider.id, project="atlas")
        entries = [{"cap": "knowledge.evidence", "args": {"entity": item.id}} for item in (first, second)]
        mission = bg.missions.create("atlas", "Review local records", "Record diagnostics", entries)["id"]
        grant = bg.missions.authorize("atlas", mission)["id"]
        with closing(sqlite3.connect(tmp_path / "brain.db")) as db, db:
            db.execute("UPDATE kw_edge SET tr=999 WHERE id=?", (edge.id,))
            db.execute("UPDATE kw_revision SET source_revision=999 WHERE entity=?", (first.id,))
        assert scan(bg, "atlas", mission, grant)["inspected"] == 1
        before, = findings(bg, "atlas", mission)
        assert before["issues"] == ["broken_source_reference", "broken_relationship"]
        assert before["duplicates"] == [{"id": second.id, "revision": 1}]

    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        result = scan(bg, "atlas", mission, grant)
        assert result["state"] == "completed" and result["inspected"] == 2
        after, history = findings(bg, "atlas", mission)
        assert before == history
        assert after["issues"] == ["missing_source_provenance"]
        assert after["duplicates"] == [{"id": first.id, "revision": 1}]
        assert bg.ops.runtime.knowledge.store.get(outsider.id, project="atlas") == outsider
        assert scan(bg, "atlas", mission, grant)["inspected"] == 2
        assert findings(bg, "atlas", mission) == [after, history]


@pytest.mark.skipif(os.name != "posix", reason="Standing grants use private POSIX storage")
def test_diagnostics_accept_a_preserved_source_revision(tmp_path, clock):
    from cassini.background_maintenance import findings, scan

    with Quasar(tmp_path) as runtime:
        bg = Background(runtime.operations)
        store = runtime.knowledge.store
        source = store.create("source", "Original edition", project="atlas")
        claim = store.create("claim", "Recorded claim", project="atlas", source_id=source.id)
        entries = [{"cap": "knowledge.evidence", "args": {"entity": claim.id}}]
        mission = bg.missions.create("atlas", "Review provenance", "Record diagnostics", entries)["id"]
        grant = bg.missions.authorize("atlas", mission)["id"]
        store.revise(source.id, "New edition", project="atlas", expected_revision=1, reason="Fixture revision")
        assert scan(bg, "atlas", mission, grant)["state"] == "completed"
        finding, = findings(bg, "atlas", mission)
        assert finding["issues"] == []
        assert store.get(claim.id, project="atlas").source_revision == 1
