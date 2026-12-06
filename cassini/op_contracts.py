"""Versioned, closed operational vocabulary. Plans and descriptors carry no authority."""
from dataclasses import dataclass

from cassini.contracts import Decision, Mode, PermissionRequest, Risk, ToolSpec
from cassini.knowledge_types import KnowledgeError, digest, encoded, identifier, read_json, screened
from cassini.permissions import PermissionBroker


class OperationError(KnowledgeError):
    pass


@dataclass(frozen=True)
class Capability:
    id: str
    description: str
    inputs: tuple[str, ...]
    output: str
    effect: str
    touches: tuple[str, ...]
    risk: Risk
    verifier: str
    version: int = 1


CATALOG = (
    Capability("math.multiply", "Multiply two signed 32-bit integers", ("a", "b"), "integer",
               "compute", (), Risk.REVERSIBLE_LOCAL, "integer_product"),
    Capability("knowledge.evidence", "Inspect current evidence in the selected project", ("entity",),
               "evidence_refs", "read", ("search",), Risk.REVERSIBLE_LOCAL, "scoped_revision"),
    Capability("scratch.create_note", "Create one private SQLite note (2048 UTF-8 bytes)", ("text",),
               "note_id", "create", ("scratch",), Risk.REVERSIBLE_NOTABLE, "content_readback"),
)


def capability(name: str, version: int = 1) -> Capability:
    for spec in CATALOG:
        if spec.id == name and type(version) is int and version == spec.version:
            return spec
    raise OperationError("Unsupported capability or version.")


def arguments(spec: Capability, args: dict, contains_key) -> str:
    if not isinstance(args, dict) or set(args) != set(spec.inputs):
        raise OperationError("Invalid capability arguments.")
    screened(args, contains_key)
    if spec.effect == "compute":
        if any(type(x) is not int or not -(2**31) <= x < 2**31 for x in args.values()):
            raise OperationError("Expected signed 32-bit integers.")
    elif spec.effect == "read":
        identifier(args["entity"])
    elif spec.effect == "create":
        value = args["text"]
        if not isinstance(value, str) or not value.strip() or len(value.encode()) > 2048:
            raise OperationError("Invalid scratch content.")
    else:
        raise OperationError("Unsupported effect.")
    return encoded(args)


def decision(spec: Capability, mode: Mode, task_mode: Mode) -> Decision:
    tool = ToolSpec(spec.id, spec.description, spec.risk, spec.touches)
    result = PermissionBroker().check(PermissionRequest(tool, mode, task_mode))
    if result != Decision.DENY and spec.effect == "create":
        return Decision.ASK
    return result


@dataclass(frozen=True)
class Action:
    node: str
    owner: str
    project: str
    job: str
    capability: str
    arguments: str
    mode: int
    task_mode: int
    binding: str

    def envelope(self) -> dict:
        spec = capability(self.capability)
        return dict(v=1, node=self.node, owner=self.owner, origin="local", project=self.project,
                    job=self.job, cap=spec.id, version=spec.version, args=read_json(self.arguments),
                    effect=spec.effect, verifier=spec.verifier, binding=self.binding, quantity=1,
                    mode=self.mode, task_mode=self.task_mode, policy=1)

    @property
    def fingerprint(self) -> str:
        return digest(self.envelope())
