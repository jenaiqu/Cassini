import json

import pytest

from cassini.contracts import Decision, Mode
from cassini.knowledge_types import KnowledgeError
from cassini.op_contracts import arguments, capability, decision
from cassini.op_plan import validate_plan


def test_registry_and_plan_have_closed_schemas():
    spec = capability("scratch.create_note")
    assert all(decision(spec, mode, Mode.FULL_ACCESS) == Decision.ASK for mode in Mode)
    for args in ({"text": "x", "approved": True}, {"text": "é" * 1025}, {"text": ""}):
        with pytest.raises(KnowledgeError):
            arguments(spec, args, lambda _: False)
    row = dict(id="s1", cap="math.multiply", version=1, args={"a": 7, "b": 12}, after=[])
    def parse(rows):
        return validate_plan(json.dumps(dict(v=1, objective="fixture", steps=rows)), lambda _: False)
    assert parse([row, dict(row, id="s2", after=["s1"])]).steps[1].after == ("s1",)
    for change in (dict(cap="shell"), dict(version=True), dict(after=["s1"]), dict(approved=True),
                   dict(args={"a": True, "b": 2}), dict(args={"a": 2**40, "b": 1})):
        with pytest.raises(KnowledgeError):
            parse([dict(row, **change)])
