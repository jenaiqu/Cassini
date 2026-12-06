"""Version-one public records and input rules for local structured knowledge."""
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from cassini.brain_rules import refuse_secrets

KINDS = ("claim", "source", "evidence", "concept", "procedure", "decision", "hypothesis", "question")
VISIBILITY = ("private", "reference", "shareable")
STATUS = ("observed", "inferred", "supported", "validated", "demonstrated")
LIFECYCLE = ("current", "retracted", "superseded")
SOURCE_TYPES = ("unknown", "user", "document", "observation", "experiment", "model", "interaction")
PROCEDURE_FIELDS = ("preconditions", "inputs", "steps", "outputs", "constraints", "limitations")


class KnowledgeError(ValueError):
    """A bounded, sanitized knowledge operation failed."""


@dataclass(frozen=True)
class Entity:
    id: str
    kind: str
    project: str | None
    visibility: str
    origin: str
    revision: int
    text: str
    data: dict
    source_id: str | None
    source_revision: int | None
    status: str
    lifecycle: str
    reason: str
    updated: str
    created: str


@dataclass(frozen=True)
class Edge:
    id: str
    source: str
    relation: str
    target: str
    source_revision: int
    target_revision: int
    state: str
    reason: str


def one_of(value: str, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise KnowledgeError("Unsupported knowledge option.")
    return value


def integer(value: int, maximum: int) -> int:
    if type(value) is not int or not 1 <= value <= maximum:
        raise KnowledgeError("Integer outside the supported range.")
    return value


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value):
        raise KnowledgeError("Invalid record identifier.")
    return value


def string(value: str, limit: int = 2000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise KnowledgeError("Missing or oversized text field.")
    return value.strip()


def encoded(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value).encode("utf-8")).hexdigest()


def screened(value: Any, contains_key: Callable[[str], bool], depth: int = 0,
             budget: list[int] | None = None) -> None:
    if budget is None:
        budget = [8192, 262144]
    budget[0] -= 1
    if depth > 5 or budget[0] < 0:
        raise KnowledgeError("Structured input exceeds inspection limits.")
    if isinstance(value, str):
        budget[1] -= len(value)
        if len(value) > 4096 or budget[1] < 0 or contains_key(value):
            raise KnowledgeError("Protected or oversized knowledge input.")
        try:
            value.encode("utf-8")
            refuse_secrets(value)
        except ValueError:
            raise KnowledgeError("Protected or invalid knowledge input.") from None
    elif isinstance(value, (dict, list)):
        if len(value) > 64:
            raise KnowledgeError("Too many fields or items.")
        if isinstance(value, dict):
            for key in value:
                if not isinstance(key, str):
                    raise KnowledgeError("Invalid structured field name.")
                screened(key, contains_key, depth + 1, budget)
        for item in value.values() if isinstance(value, dict) else value:
            screened(item, contains_key, depth + 1, budget)
    elif value is not None and type(value) not in (bool, int):
        raise KnowledgeError("Unsupported structured value.")


def read_json(raw: str, max_bytes: int = 65536) -> Any:
    def unique(pairs: list) -> dict:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise KnowledgeError("Repeated structured field.")
        return result

    try:
        if not isinstance(raw, str) or len(raw) > max_bytes or len(raw.encode()) > max_bytes:
            raise KnowledgeError("Structured input exceeds its size limit.")
        return json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError, UnicodeError):
        raise KnowledgeError("Invalid or oversized structured input.") from None


def fields(kind: str, data: dict | None) -> dict:
    if data is None:
        data = {}
    allowed = {
        "source": {"type", "reference", "excerpt", "method", "fingerprint"},
        "claim": {"subject", "predicate", "value", "unit", "conditions", "as_of"},
        "evidence": {"outcome", "conditions", "cause", "lesson", "method"},
        "procedure": {"objective", *PROCEDURE_FIELDS},
        "question": {"gap"}, "hypothesis": set(), "decision": set(), "concept": set(),
    }
    if not isinstance(data, dict) or data.keys() - allowed[kind]:
        raise KnowledgeError("Unexpected knowledge fields.")
    if kind == "source":
        data = {"type": "unknown", **data}
        one_of(data["type"], SOURCE_TYPES)
    if kind == "procedure":
        string(data.get("objective"))
        for field in PROCEDURE_FIELDS:
            items = data.get(field)
            if not isinstance(items, list) or len(items) > 32 or (field == "steps" and not items):
                raise KnowledgeError("Invalid procedure field.")
            for item in items:
                string(item, 500)
    else:
        for item in data.values():
            string(item)
    if kind == "evidence" and "outcome" in data:
        one_of(data["outcome"], ("success", "failure"))
    if kind == "claim" and data and not {"subject", "predicate", "value"} <= data.keys():
        raise KnowledgeError("Incomplete structured proposition.")
    if len(encoded(data).encode()) > 16384:
        raise KnowledgeError("Knowledge fields exceed the record size limit.")
    return data
