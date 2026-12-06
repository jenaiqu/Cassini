"""Measure scoped graph inspection, discovery and repair on disposable fixtures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from cassini.knowledge_types import encoded
from cassini.mission_followup import discover, repair
from cassini.mission_records import checkpoint, inspect
from cassini.mission_work import _insert
from cassini.missions import Missions
from cassini.runtime import Quasar
from tools.m3_runtime_bench import environment, measure, rss


def sample(path, size):
    with Quasar(path) as rt:
        service = Missions(rt.operations)
        entity = rt.knowledge.store.create("claim","Synthetic calibration question",project="atlas")
        item = {"cap":"knowledge.evidence","args":{"entity":entity.id}}
        key = service.create("atlas","Measure research","Inspect evidence",[item])["id"]
        with patch("cassini.missions.confirm_terminal",return_value=True):
            grant = service.authorize("atlas",key)["id"]
        with rt.operations.store.transaction() as db:
            for _ in range(size//2):
                request = uuid4().hex
                root = _insert(db,key,None,grant,request,-1,"Fixture batch",None)
                _insert(db,key,root,grant,request,0,"Fixture objective",item)
        request = uuid4().hex
        found = discover(service,"atlas",key,grant,request)
        assert found["source"]["entity"] == entity.id
        child = found["child"]
        graph = measure(lambda: inspect(service,"atlas",key,"progress"))
        revisit = measure(lambda: discover(service,"atlas",key,grant,request))
        check = measure(lambda: repair(service,"atlas",key,grant,child))
        save = measure(lambda: checkpoint(service,"atlas",key))
        assert len(inspect(service,"atlas",key,"progress")) == size+2
        assert not rt._ledger.totals()
        return dict(objectives=size+2,graph=graph,replay=revisit,repair_check=check,checkpoint=save)


def main():
    with TemporaryDirectory() as tmp:
        before = rss()
        cases = [sample(Path(tmp)/str(n),n) for n in (8,98,254)]
        print(encoded(dict(host=environment(),rss_before=before,rss_after=rss(),cases=cases)))


if __name__ == "__main__":
    main()
