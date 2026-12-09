"""Opt-in, content-free diagnostics for one inference call."""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

_trace: ContextVar[deque | None] = ContextVar("inference_trace", default=None)


@contextmanager
def capture() -> Iterator[deque]:
    records = deque(maxlen=8)
    token = _trace.set(records)
    try:
        yield records
    finally:
        _trace.reset(token)


def record(stage: str, code: str, **metadata) -> None:
    records = _trace.get()
    if records is not None:
        records.append(dict(stage=stage, code=code, **metadata))


def outcome_details(result, attempts) -> dict:
    if result.error in ("invalid_response", "targets_exhausted", "provider_failed") and attempts:
        stage = attempts[-1]["stage"]
    elif result.error == "invalid_response":
        stage = "response_validation"
    elif result.error == "inference_unavailable":
        stage = "adapter"
    elif result.error:
        stage = "request_preparation"
    else:
        stage = "response"
    return dict(stage=stage, code=result.error or "completed", attempts=list(attempts),
                persistence_error=result.persistence_error, ledger_errors=result.ledger_errors)


def reply_hint(diagnostic: dict) -> str | None:
    attempts = diagnostic.get("attempts", ())
    code = attempts[-1]["code"] if attempts else None
    return {
        "reasoning_limit": "The model used its output limit on reasoning and returned no final answer. Try a higher output limit or a non-thinking model.",
        "empty_at_limit": "The model reached its output limit before returning an answer. Try a higher output limit.",
        "reasoning_only": "The model returned reasoning without a final answer. Try a non-thinking model.",
        "empty_content": "The model server returned an empty answer. Check the model in Systems.",
        "malformed_response": "The model server returned an invalid response format.",
        "unexpected_stream": "The model server streamed a reply to a non-streaming request.",
        "timeout": "The model server timed out before completing its reply.",
        "interrupted_response": "The connection closed before the model reply was complete.",
        "http_error": "The model server returned an HTTP error. See diagnostics for the status.",
    }.get(code)
