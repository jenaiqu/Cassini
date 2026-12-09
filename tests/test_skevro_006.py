"""Regression fixtures for the reconstructed 0.0.6 workstation."""
import os
import tkinter as tk

import pytest

from cassini.runtime import Quasar
from skevro.activity import audit_line, entry_metadata
from skevro.app import Application
from skevro.core import DesktopCore
from skevro.history import matches
from skevro.session import save_layout
from skevro.systems import resource_text
from test_skevro import wait_for_ui


def test_scoped_project_related_jobs_knowledge_and_record_source(tmp_path):
    core = DesktopCore(tmp_path / "data", tmp_path / "missing.toml")
    with Quasar(core.data) as runtime:
        source = runtime.knowledge.store.create("source", "Filed field note", project="atlas")
        claim = runtime.knowledge.store.create("claim", "Recorded observation", project="atlas", source_id=source.id)
        runtime.knowledge.store.create("source", "Different project", project="other")
        job = runtime.operations.propose("b"*32, "math.multiply", {"a": 3, "b": 4}, project="atlas")
    records = core.projects("atlas", related=True)
    assert {record["id"] for record in records["knowledge"]} == {source.id, claim.id}
    assert [record["id"] for record in records["jobs"]] == [job["id"]]
    assert core.projects("other", related=True)["jobs"] == []
    detail = core.inspect_knowledge(claim.id, "atlas")
    assert detail["record"]["text"] == "Recorded observation"
    assert detail["provenance"]["source"]["id"] == source.id


def test_local_history_and_unavailable_telemetry():
    items = [dict(id="abcdef", project="atlas"), dict(id="xyz", project=None)]
    assert matches(items, "Atlas ABC") == items[:1]
    assert matches(items, "missing") == []
    assert resource_text(dict(cpu_percent=25, available_disk=2**31)) == (
        "CPU use   25.0%\nAvailable memory   Unavailable\nAvailable storage   2.00 GiB")


def test_default_operations_scope_loads_without_a_project_slug(tmp_path):
    core = DesktopCore(tmp_path / "data", tmp_path / "missing.toml")
    assert core.operations("")["jobs"] == []


def test_activity_categories_preserve_real_severity_and_sanitization():
    event = dict(at=20, kind="recovery_required", job="a"*32, seq=22, detail="fixture private payload")
    line = audit_line(event, history=False)
    assert entry_metadata("Events", line) == ("Operations", "Warning")
    assert "private" not in line and "a"*32 not in line
    assert entry_metadata("Events", "12:00:00 Desktop · Refresh failed") == ("Desktop", "Error")
    assert entry_metadata("Diagnostics", "12:00:00 DEGRADED  Provider configuration") == ("Diagnostics", "Warning")


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="Requires native Tk")
def test_core_ready_with_slow_intro_and_default_activity_filter(tmp_path, monkeypatch):
    backend = DesktopCore(tmp_path / "data", tmp_path / "missing.toml")
    backend.diagnostics()
    save_layout(backend.data / "skevro-layout.json", {"onboarded": True, "space": "Core"})
    # First frame is enough for this fixture. Workspace readiness must not depend on later frames.
    monkeypatch.setattr("skevro.boot.FRAMES", (("Draw", "draw", 100, 10000),))
    root = tk.Tk()
    application = Application(root, backend)
    try:
        wait_for_ui(root, lambda: application.ready and application.pending is None)
        assert not application.boot.visual_done
        console = application.console
        error = "12:00:00  Desktop · Refresh failed"
        console.append("Events", error)
        console.severity.set("Error")
        console.render()
        assert error in console.views["Events"].get("1.0", "end")
        assert "opened local SQLite" not in console.views["Events"].get("1.0", "end")
    finally:
        application.close()
