import dataclasses
import hashlib
import pathlib

import pytest

from cassini import contracts as c

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_contracts_file_is_unchanged():
    raw = (ROOT / "cassini" / "contracts.py").read_bytes().replace(b"\r\n", b"\n")
    expected = (ROOT / "specs" / "contracts.sha256").read_text().strip()
    assert hashlib.sha256(raw).hexdigest() == expected


def test_event_fields_and_frozen():
    names = [f.name for f in dataclasses.fields(c.Event)]
    assert names == ["id", "task_id", "seq", "ts", "kind", "data"]
    event = c.Event(1, "t", 1, "2026-01-01T00:00:00+00:00", "note", {})
    with pytest.raises(dataclasses.FrozenInstanceError):
        event.kind = "other"


def test_risk_levels_are_ordered():
    assert c.Risk.REVERSIBLE_LOCAL < c.Risk.REVERSIBLE_NOTABLE < c.Risk.HARD_TO_UNDO < c.Risk.HARD_LIMIT


def test_mode_levels_are_ordered():
    assert c.Mode.LIMITED < c.Mode.NORMAL < c.Mode.UNRESTRICTED < c.Mode.FULL_ACCESS


def test_provider_errors():
    err = c.ProviderError("boom", retryable=False, status=500)
    assert err.retryable is False and err.status == 500
    limit = c.RateLimitError("slow down")
    assert isinstance(limit, c.ProviderError) and limit.retryable is True and limit.status == 429
