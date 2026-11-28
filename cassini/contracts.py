"""Frozen contracts for Cassini.

Changing a signature here needs the architect's approval. A hash of this file is
checked by tests/test_contracts.py, so any edit turns the suite red on purpose.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any, Mapping, Protocol, runtime_checkable


@dataclass(frozen=True)
class Event:
    """One entry in the append-only event log."""

    id: int
    task_id: str
    seq: int
    ts: str
    kind: str
    data: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True)
class ModelRequest:
    role_name: str
    messages: tuple[ChatMessage, ...]
    max_tokens: int | None = None
    temperature: float | None = None


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int
    completion_tokens: int


@dataclass(frozen=True)
class ModelResponse:
    """`finish_reason` is metadata ("stop", "length", ...), not identity, so it is
    left out of equality. None means the provider did not say."""

    text: str
    usage: Usage
    provider: str
    model: str
    finish_reason: str | None = field(default=None, compare=False)


class ProviderError(Exception):
    """A provider call failed. `retryable` tells the gateway whether to fail over.
    `retry_after` is the provider's own wait hint in seconds, when it gave one."""

    def __init__(
        self, message: str, *, retryable: bool, status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status = status
        self.retry_after = retry_after


class RateLimitError(ProviderError):
    def __init__(
        self, message: str, *, status: int | None = 429, retry_after: float | None = None
    ) -> None:
        super().__init__(message, retryable=True, status=status, retry_after=retry_after)


@runtime_checkable
class Provider(Protocol):
    name: str

    def complete(self, model: str, request: ModelRequest) -> ModelResponse: ...


class Risk(IntEnum):
    REVERSIBLE_LOCAL = 0
    REVERSIBLE_NOTABLE = 1
    HARD_TO_UNDO = 2
    HARD_LIMIT = 3


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    risk: Risk
    touches: tuple[str, ...]


@runtime_checkable
class Tool(Protocol):
    spec: ToolSpec

    def run(self, args: Mapping[str, Any]) -> Mapping[str, Any]: ...


class Mode(IntEnum):
    LIMITED = 0
    NORMAL = 1
    UNRESTRICTED = 2
    FULL_ACCESS = 3


class Decision(Enum):
    ALLOW = "allow"
    ALLOW_AND_FLAG = "allow_and_flag"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True)
class PermissionRequest:
    """The effective mode is the lower of `mode` and `task_mode` (when given)."""

    tool: ToolSpec
    mode: Mode
    task_mode: Mode | None = None


@runtime_checkable
class PermissionCheck(Protocol):
    def check(self, request: PermissionRequest) -> Decision: ...
