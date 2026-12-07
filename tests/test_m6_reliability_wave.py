import os
from uuid import uuid4

import pytest

from cassini.background import Background
from cassini.mission_records import inspect
from cassini.mission_work import generate
from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Standing grants require verified private POSIX storage")


@pytest.mark.parametrize("boundary", ["selection", "claim"])
def test_revoked_grant_releases_a_linked_unstarted_job(tmp_path, monkeypatch, boundary):
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    monkeypatch.setattr("cassini.background.resource_ready", lambda _: True)
    with Quasar(tmp_path) as rt:
        bg = Background(rt.operations)
        scope = [{"cap": "math.multiply", "args": {"a": 6, "b": 7}}]
        mission = bg.missions.create("atlas", "Exercise grant loss", "Link an unstarted job", scope)["id"]
        grant = bg.missions.authorize("atlas", mission)["id"]
        root = generate(bg.missions, "atlas", mission, grant, uuid4().hex)["id"]
        child = next(row["id"] for row in inspect(bg.missions, "atlas", mission, "progress") if row["parent"] == root)
        task = bg.enqueue("atlas", mission, grant, child)
        fence = bg.start()
        _, job = bg._select(fence)
        if boundary == "claim":
            run = bg.ops.run

            def revoke_then_claim(*args, **kwargs):
                bg.missions.revoke("atlas", mission, grant)
                return run(*args, **kwargs)

            monkeypatch.setattr(bg.ops, "run", revoke_then_claim)
        else:
            bg.missions.revoke("atlas", mission, grant)
        assert bg.tick(fence) is None
        assert bg.inspect("atlas", task)["state"] == "blocked"
        assert bg.ops.inspect(job, project="atlas")["state"] == "cancelled"
        assert bg.ops.records(project="atlas", job=job, view="attempts") == []
