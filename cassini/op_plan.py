"""Untrusted model proposals, parsed into ordered steps. No dispatch path."""
import re
from dataclasses import dataclass

from cassini.knowledge_types import encoded, read_json, screened
from cassini.op_contracts import OperationError, arguments, capability


@dataclass(frozen=True)
class Step:
    id: str
    capability: str
    args: str
    after: tuple[str, ...]


@dataclass(frozen=True)
class Plan:
    objective: str
    steps: tuple[Step, ...]


def _inputs(spec, args, after, steps, contains_key):
    if not isinstance(args, dict):
        raise OperationError("Invalid step arguments.")
    probe = dict(args)
    for field, value in args.items():
        if isinstance(value, dict):
            if (spec.id != "math.multiply" or set(value) != {"step", "field"} or value["field"] != "value"
                    or value["step"] not in after or not any(
                        s.id == value["step"] and s.capability == "math.multiply" for s in steps)):
                raise OperationError("Invalid typed dependency output.")
            probe[field] = 0
    arguments(spec, probe, contains_key)
    return encoded(args)


def validate_plan(raw: str, contains_key) -> Plan:
    doc = read_json(raw, 16384)
    screened(doc, contains_key)
    if not isinstance(doc, dict) or doc.keys() != {"v", "objective", "steps"}:
        raise OperationError("Invalid plan fields.")
    if type(doc["v"]) is not int or doc["v"] != 1:
        raise OperationError("Unsupported plan version.")
    objective, rows = doc["objective"], doc["steps"]
    if not isinstance(objective, str) or not objective.strip() or len(objective) > 1000:
        raise OperationError("Invalid plan objective.")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 16:
        raise OperationError("Plan needs one to sixteen steps.")
    steps, known, links = [], set(), 0
    for row in rows:
        if not isinstance(row, dict) or row.keys() != {"id", "cap", "version", "args", "after"}:
            raise OperationError("Invalid step fields.")
        name, after = row["id"], row["after"]
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name) or name in known:
            raise OperationError("Invalid or duplicate step identifier.")
        if not isinstance(after, list) or any(type(x) is not str or x not in known for x in after):
            raise OperationError("Dependencies must reference earlier steps.")
        links += len(after)
        if len(set(after)) != len(after) or links > 32:
            raise OperationError("Duplicate or excessive dependencies.")
        spec = capability(row["cap"], row["version"])
        steps.append(Step(name, spec.id, _inputs(spec, row["args"], after, steps, contains_key), tuple(after)))
        known.add(name)
    return Plan(objective, tuple(steps))
