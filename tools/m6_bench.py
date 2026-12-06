"""Measure bounded deterministic background slices with disposable data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch
from uuid import uuid4

from cassini.background import Background
from cassini.knowledge_types import encoded
from cassini.mission_records import inspect
from cassini.mission_work import generate
from cassini.runtime import Quasar
from tools.m3_runtime_bench import distribution, elapsed, environment, measure, rss


def main() -> None:
    with TemporaryDirectory() as tmp, Quasar(Path(tmp)) as rt:
        bg = Background(rt.operations)
        before = rss()
        idle = measure(bg.status)
        samples = []
        with patch("cassini.missions.confirm_terminal",return_value=True):
            fence = bg.start()
            for _ in range(13):
                key = bg.missions.create("atlas","Fixture","One receipt",[
                    {"cap":"math.multiply","args":{"a":6,"b":7}}])["id"]
                grant = bg.missions.authorize("atlas",key)["id"]
                root = generate(bg.missions,"atlas",key,grant,uuid4().hex)["id"]
                child = next(r["id"] for r in inspect(bg.missions,"atlas",key,"progress") if r["parent"]==root)
                schedule = bg.enqueue("atlas",key,grant,child)
                start = perf_counter_ns()
                result = bg.tick(fence)
                samples.append(elapsed(start))
                assert result["result"] == {"value":42} and bg.inspect("atlas",schedule)["state"]=="completed"
            empty_tick = measure(lambda: bg.tick(fence))
            bg.release(fence)
        assert not rt._ledger.totals()
        print(encoded(dict(host=environment(),status_ms=idle,verified_tick_ms=distribution(samples[2:]),
                           empty_tick_ms=empty_tick,provider_calls=0,rss_before=before,rss_after=rss())))


if __name__ == "__main__":
    main()
