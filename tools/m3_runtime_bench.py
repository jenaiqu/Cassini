"""Repeatable runtime-only measurements. Run as python -m tools.m3_runtime_bench."""
import argparse
import json
import math
import os
import platform
import sqlite3
import statistics
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import cassini
from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import ModelResponse, Usage
from cassini.runtime import Quasar
from cassini.runtime_contracts import Interaction


def elapsed(start):
    return (perf_counter_ns() - start) / 1e6


def distribution(samples):
    return [round(statistics.median(samples), 4), round(sorted(samples)[math.ceil(.95 * len(samples))-1], 4)]


def measure(operation, count=11):
    for _ in range(2):
        operation()
    samples = []
    for _ in range(count):
        start = perf_counter_ns()
        operation()
        samples.append(elapsed(start))
    return distribution(samples)


def rss():
    path = Path("/proc/self/status")
    if not path.exists():
        return {}
    return {row.split(":")[0]: int(row.split()[1]) for row in path.read_text().splitlines()
            if row.startswith(("VmRSS:", "VmHWM:"))}


def environment():
    return dict(os=platform.platform(), python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                cpus=os.cpu_count())


class Synthetic:
    name = "fixture"

    def __init__(self, grounded):
        self.grounded, self.calls = grounded, 0

    def complete(self, model, request):
        has_reference = any("willow-17" in message.content for message in request.messages)
        assert has_reference == self.grounded
        self.calls += 1
        return ModelResponse("The synthetic sample was inspected.", Usage(12, 8), self.name, model)


def startup(root):
    env = {**os.environ, "PYTHONPATH": str(Path(cassini.__file__).resolve().parents[1])}
    def run(args):
        subprocess.run([sys.executable, "-m", "cassini", *args], cwd=root, env=env, check=True,
                       capture_output=True)

    def fresh_status():
        with TemporaryDirectory(dir=root) as directory:
            run(["--config", str(root / "absent.toml"), "--data-dir", directory, "status"])

    return {"help": measure(lambda: run(["--help"]), 7), "fresh_status": measure(fresh_status, 7)}


def seed(runtime, grounded):
    for i in range(1000):
        topic = ("solar", "wetland", "marine", "orchard", "transit", "ceramic", "radar")[i % 7]
        runtime.memory.remember(f"Field maintenance report {i}. Inspect {topic} metering.",
                                project=(None, "atlas", "boreal")[i % 3], pinned=i % 8 == 0)
    if grounded:
        web = runtime.knowledge
        with web.store.transaction():
            for i in range(1000):
                web.store.create("concept", f"Field maintenance rule {i}", project="atlas",
                                 visibility="reference")
            web.store.create("claim", "Azurite sample is kept on willow-17", project="atlas",
                             visibility="reference")


def run(root, grounded):
    fake = Synthetic(grounded)
    provider = ProviderConfig("fixture", "http://127.0.0.1", None)
    cfg = Config({"fixture": provider}, {"chat": (RoleTarget("fixture", "mock", 4096),)})
    directory = root / ("grounded" if grounded else "ordinary")
    with Quasar(directory, cfg, provider_factory=lambda *_: fake) as runtime:
        seed(runtime, grounded)
    with Quasar(directory, cfg, provider_factory=lambda *_: fake) as runtime:
        interaction = Interaction("Where is the azurite sample?", "chat", project="atlas")
        first = runtime.submit(interaction)
        query = Interaction(interaction.text, "chat", conversation_id=first.conversation_id)
        for _ in range(4):
            assert runtime.submit(query).response
        before = rss()
        turn, memory, assembly = [], [], []
        for _ in range(200):
            start = perf_counter_ns()
            result = runtime.submit(query)
            turn.append(elapsed(start))
            assert result.response and not (result.ledger_errors or result.persistence_error or result.error)
            memory.append(result.context.memory_ms)
            assembly.append(result.context.context_ms)
        after = rss()
        assert fake.calls == 205
        def persist():
            seq = runtime._store.start(first.conversation_id, "Synthetic durability check")
            runtime._store.finish(first.conversation_id, seq, reply="Finished")

        writes = measure(persist)
    return dict(turn=distribution(turn), retrieval=distribution(memory), assembly=distribution(assembly),
                persist_pair=writes, measured_calls=fake.calls-5, rss_before=before, rss_after=after,
                db_bytes={p.name: p.stat().st_size for p in directory.glob("*.db")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ordinary-only", action="store_true", help="Also works on the accepted M2 checkout")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        result = dict(environment=environment(), startup=startup(root), ordinary=run(root, False))
        if not args.ordinary_only:
            result["grounded"] = run(root, True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
