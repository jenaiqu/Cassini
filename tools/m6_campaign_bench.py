"""Measure local research, checkpoints and maintenance on disposable data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time
from unittest.mock import patch
from uuid import uuid4

from cassini.background import Background
from cassini.background_maintenance import scan
from cassini.background_research import discover, inspect
from cassini.mission_records import checkpoint
from cassini.runtime import Quasar
from tools.m3_runtime_bench import distribution, elapsed, environment, measure, rss


def _prepared(bg):
    web = bg.ops.runtime.knowledge
    entity = web.store.create("claim", "Unverified calibration observation", project="atlas")
    scope = [{"cap": "knowledge.evidence", "args": {"entity": entity.id}}]
    mission = bg.missions.create("atlas", "Fixture research", "Inspect evidence", scope)["id"]
    grant = bg.missions.authorize("atlas", mission)["id"]
    return mission, grant


def _round(path):
    with Quasar(path) as runtime, patch("cassini.missions.confirm_terminal", return_value=True):
        bg = Background(runtime.operations)
        mission, grant = _prepared(bg)
        start = perf_counter_ns()
        result = scan(bg, "atlas", mission, grant)
        maintenance = elapsed(start)
        assert result["inspected"] == 1
        session = discover(bg, "atlas", mission, grant, uuid4().hex)["session"]
        fence = bg.start()
        assert bg.tick(fence)["state"] == "completed"
        bg.release(fence)
    with Quasar(path) as runtime:
        bg = Background(runtime.operations)
        fence = bg.start()
        start = perf_counter_ns()
        bg.tick(fence)
        resumed = inspect(bg, "atlas", session)
        resume = elapsed(start)
        assert resumed["state"] == "completed"
        saved = measure(lambda: checkpoint(bg.missions, "atlas", mission))
        bg.release(fence)
        assert not runtime._ledger.totals()
    return maintenance, resume, saved[0]


def main() -> None:
    cpu = process_time()
    with TemporaryDirectory() as root:
        samples = [_round(Path(root) / str(i)) for i in range(13)][2:]
    maintenance, resume, checkpoint_times = zip(*samples, strict=True)
    print(json.dumps(dict(host=environment(), maintenance_ms=distribution(maintenance),
                          reopen_resume_report_ms=distribution(resume),
                          checkpoint_run_medians_ms=distribution(checkpoint_times),
                          cpu_seconds=round(process_time()-cpu, 3), provider_calls=0, rss=rss())))


if __name__ == "__main__":
    main()
