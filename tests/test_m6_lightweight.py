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
