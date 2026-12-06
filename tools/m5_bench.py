"""Measure disposable foreground missions using synthetic terminal consent."""
import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch
from uuid import uuid4

from cassini.mission_records import checkpoint, inspect
from cassini.mission_work import advance, generate, revise
from cassini.missions import Missions
from cassini.runtime import Quasar
from tools.m3_runtime_bench import distribution, elapsed, environment, rss

ITEM = {"cap":"math.multiply","args":{"a":6,"b":7}}


def sample(service, timed):
    mission = timed("mission", service.create, "atlas", "Fixture", "One verified receipt", [ITEM])["id"]
    grant = timed("approval", service.authorize, "atlas", mission)["id"]
    timed("grant_view", inspect, service, "atlas", mission, "grants")
    root = timed("decompose", generate, service, "atlas", mission, grant, uuid4().hex)["id"]
    rows = timed("graph_view", inspect, service, "atlas", mission, "progress")
    child = next(r["id"] for r in rows if r["parent"] == root)
    timed("revision", revise, service, "atlas", mission, child, 1, ITEM, "Repeat arithmetic method")
    result = timed("advance", advance, service, "atlas", mission, grant, root)
    assert result["result"] == {"value":42}
    saved = timed("checkpoint", checkpoint, service, "atlas", mission)
    snapshot = timed("recovery_view", inspect, service, "atlas", mission, "restore", saved)
    assert all(row["state"]=="verified" for row in snapshot["objectives"])
    return mission


def main() -> None:
    samples = defaultdict(list)
    def timed(name, fn, *args):
        start = perf_counter_ns()
        result = fn(*args)
        samples[name].append(elapsed(start))
        return result

    with TemporaryDirectory() as directory, Quasar(Path(directory)) as runtime:
        service = Missions(runtime.operations)
        before = rss()
        with patch("cassini.missions.confirm_terminal", return_value=True):
            for _ in range(22):
                mission = sample(service, timed)
        after = rss()
        conn = sqlite3.connect
        trace = []
        def traced(*args, **kwargs):
            db = conn(*args, **kwargs)
            db.set_trace_callback(trace.append)
            return db

        with patch("cassini.op_store.sqlite3.connect", traced):
            assert inspect(service,"atlas",mission,"progress")
        report = {name: distribution(values[2:]) for name, values in samples.items()}
        print(json.dumps(dict(host=environment(),ms=report,rss_before=before,rss_after=after,
                              graph_selects=sum(s.lstrip().upper().startswith("SELECT") for s in trace),
                              provider_calls=0), indent=2))


if __name__ == "__main__":
    main()
