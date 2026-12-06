"""Offline M4 measurements against synthetic data in a disposable private directory."""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch
from uuid import uuid4

from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import Mode, ModelResponse, Usage
from cassini.op_contracts import arguments, capability, decision
from cassini.op_planning import draft
from cassini.runtime import Quasar
from tools.m3_runtime_bench import distribution, elapsed, environment, rss


class Fixture:
    name = "fixture"

    def __init__(self):
        self.calls = 0

    def complete(self, model, request):
        self.calls += 1
        assert request.role_name == "plan"
        step = dict(id="s", cap="math.multiply", version=1, args={"a":3,"b":4}, after=[])
        return ModelResponse(json.dumps(dict(v=1,objective="fixture",steps=[step])), Usage(8,4), self.name, model)


def seed(ops, size):
    # Deterministic, scoped job headers for scaling the index and aggregate queries.
    with ops.store.transaction() as db:
        for i in range(size):
            project = "bench" if i % 2 else "other"
            state = ("completed","failed","interrupted","queued")[(i // 2) % 4]
            db.execute("INSERT INTO op_job VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL,?)",
                       (f"{i:032x}",ops.owner,project,f"{i:032x}","math.multiply",'{"a":3,"b":4}',
                        "",0,0,"fixture",state,i))


def sql_counts(ops, job):
    original = sqlite3.connect
    counts = Counter()
    def traced(*args, **kwargs):
        db = original(*args, **kwargs)
        db.set_trace_callback(lambda s: counts.update([s.split()[0].upper()]))
        return db
    out = {}
    with patch("cassini.op_store.sqlite3.connect", traced):
        for name, call in (("status",lambda:ops.inspect(job,project="bench")),
                           ("audit",lambda:ops.records(job=job,project="bench",view="audit")),
                           ("diagnostics",lambda:ops.diagnostics(project="bench"))):
            counts.clear()
            call()
            out[name] = dict(counts)
    return out


def one(ops, measure):
    spec = capability("math.multiply")
    opts = {"project":"bench"}
    measure("discovery",ops.capabilities)
    measure("arguments",lambda:arguments(spec,{"a":5,"b":6},ops.runtime._contains_key))
    measure("policy",lambda:decision(spec,Mode.LIMITED,Mode.LIMITED))
    job = measure("propose",lambda:ops.propose(uuid4().hex,spec.id,{"a":5,"b":6},**opts))["id"]
    measure("submit",lambda:ops.submit(job,**opts))
    assert measure("calculate",lambda:ops.run(job,**opts))["result"]["value"] == 30
    measure("status",lambda:ops.inspect(job,**opts))
    measure("audit",lambda:ops.records(job=job,view="audit",**opts))
    measure("recovery_list",lambda:ops.records(view="recovery",**opts))
    measure("diagnostics",lambda:ops.diagnostics(**opts))
    return job


def run(path, size):
    fake = Fixture()
    config = Config({"fixture":ProviderConfig("fixture","http://127.0.0.1",None)},
                    {"plan":(RoleTarget("fixture","synthetic",4096),)})
    samples = defaultdict(list)
    def measure(name, call):
        start = perf_counter_ns()
        result = call()
        samples[name].append(elapsed(start))
        return result
    with Quasar(path,config,provider_factory=lambda *_:fake) as rt:
        ops = rt.operations
        seed(ops,size)
        claim = rt.knowledge.store.create("claim","synthetic measurement",project="bench")
        before = rss()
        for _ in range(22):
            job = one(ops,measure)
            measure("evidence",lambda:ops.evidence(claim.id,"bench"))
            data = measure("plan",lambda:draft(ops,uuid4().hex,"Propose fixture math",project="bench",model=True))
            assert data["state"] == "draft"
            if ops.capabilities()[-1]["available"]:
                note = ops.propose(uuid4().hex,"scratch.create_note",{"text":"synthetic scratch"},project="bench")
                with patch("cassini.operations.owner_consent",return_value=True):
                    measure("approval",lambda:ops.approve(note["id"],project="bench"))
                assert measure("scratch",lambda:ops.run(note["id"],project="bench"))["state"]=="completed"
        assert fake.calls == 22 and rt._ledger.totals()[0].calls == 22
        counts = sql_counts(ops,job)
    return dict(seed_jobs=size, ms={k:distribution(v[2:]) for k,v in samples.items()}, measured_model_calls=20,
                sql=counts,rss_start=before,rss_end=rss(),db_bytes=(path/"conversations.db").stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes",type=int,nargs="+",default=[100,1000,10000])
    sizes = parser.parse_args().sizes
    if any(s not in (100,1000,10000) for s in sizes):
        parser.error("choose 100, 1000 or 10000")
    with TemporaryDirectory() as tmp:
        print(json.dumps(dict(host=environment(),runs=[run(Path(tmp)/str(s),s) for s in sizes]),indent=2))


if __name__ == "__main__":
    main()
