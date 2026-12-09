"""Startup phases describe real checks and do not dispatch inference."""
import os
import threading
import tkinter as tk

import pytest

from cassini.config import ModelError
from cassini.model_settings import state
from cassini.runtime_contracts import RuntimeError as CoreError
from skevro.app import Application
from skevro.core import DesktopCore
from skevro.motion import Motion
from skevro.startup import check_model, initialize, quick_check
from test_local_model_manager import server as server  # noqa: F401
from test_skevro import wait_for_ui
from tools.skevro_archer_preview import HEIGHT, WIDTH, storyboard


def test_fresh_offline_profile_opens_and_skips_inference(tmp_path):
    core = DesktopCore(tmp_path / "data", tmp_path / "absent.toml")
    records = []
    result, selected = initialize(core, lambda *row: records.append(row))
    assert result["core"] == "ready" and selected is None
    assert ("Ready", "SQLite integrity checked") in records
    assert ("Skipped", "No managed model selected") in records


def test_real_sqlite_damage_is_detected(tmp_path):
    db = tmp_path / "broken.db"
    db.write_bytes(b"synthetic broken database" * 200)
    with pytest.raises(CoreError, match="Could not read broken.db"):
        quick_check(db)


def test_offline_ollama_probe_is_degraded_and_keeps_selected_model(tmp_path, monkeypatch):
    core = DesktopCore(tmp_path / "data", tmp_path / "absent.toml")
    selected = dict(runtime="ollama", endpoint="http://127.0.0.1:11434", model="fixture", profile="standard")
    state(core.data, lambda doc: doc.update(active=selected))

    def unavailable(*_args):
        raise ModelError("Local runtime unavailable")

    monkeypatch.setattr("skevro.startup.models", unavailable)
    records = []
    emit = lambda *row: records.append(row)  # noqa: E731
    result, saved = initialize(core, emit)
    notice = check_model(saved, emit)
    assert result["core"] == "ready" and saved == selected
    assert ("Degraded", "Local runtime unavailable") in records
    assert "Retry" in notice


def test_model_probe_distinguishes_available_from_resident(monkeypatch):
    monkeypatch.setattr("skevro.startup.models", lambda *_, loaded=False: [] if loaded else ["fixture"])
    records = []
    check_model(dict(runtime="ollama", endpoint="http://127.0.0.1:11434", model="fixture"),
                lambda *row: records.append(row))
    assert ("Ready", "Local runtime reachable; selected model listed") in records
    assert ("Skipped", "Model is not resident") in records
    assert records[-1][0] == "Skipped"


def test_motion_cancellation_and_reduced_motion(monkeypatch):
    scheduled, rendered = [], []
    time = [1]
    monkeypatch.setattr("skevro.motion.monotonic", lambda: time[0])
    motion = Motion(lambda _, callback: scheduled.append(callback), lambda: False)
    motion.play(180, rendered.append)
    assert rendered == [0]
    motion.cancel()
    scheduled.pop()()
    assert rendered == [0]
    reduced = Motion(None, lambda: True)
    reduced.play(180, rendered.append)
    assert rendered == [0, 1]


def test_archer_frames_have_fixed_grid_and_bounded_timing():
    frames = storyboard()
    assert 1000 <= sum(f["ms"] for f in frames) <= 2000
    assert [f["label"] for f in frames[-4:]] == ["Raise", "Draw", "Release", "Settle"]
    for frame in frames:
        assert len(frame["text"].splitlines()) == HEIGHT
        assert all(len(line) == WIDTH for line in frame["text"].splitlines())


def test_selected_provider_uses_real_loopback_discovery(tmp_path, server):
    core = DesktopCore(tmp_path / "data", tmp_path / "absent.toml")
    core.model("connect", runtime="ollama", url=server.url, model="first", gguf=None)
    records = []
    result, selected = initialize(core, lambda *row: records.append(row))
    check_model(selected, lambda *row: records.append(row))
    assert result["core"] == "ready"
    assert ("Ready", "Managed chat route validated") in records
    assert ("Ready", "Local runtime reachable; selected model listed") in records
    assert not state(core.data).get("last_test")


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="Requires native Tk display")
def test_window_opens_and_closes_while_provider_probe_is_blocked(tmp_path, monkeypatch):
    core = DesktopCore(tmp_path / "data", tmp_path / "absent.toml")
    state(core.data, lambda doc: doc.update(
        active=dict(runtime="ollama", endpoint="http://127.0.0.1:11434", model="fixture", profile="standard")))
    release, probing = threading.Event(), threading.Event()

    def probe(_selected, emit):
        probing.set()
        release.wait(5)
        emit("Degraded", "Fixture runtime unavailable")
        return "Fixture unavailable"

    monkeypatch.setattr("skevro.boot.check_model", probe)
    root = tk.Tk()
    app = Application(root, core)
    try:
        wait_for_ui(root, lambda: app.ready and probing.is_set())
        app.close()
        assert app.closing and app.pending is None and not app.timers
    finally:
        app.close()
        release.set()
        if app.boot.probe:
            app.boot.probe.join(5)


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="Requires native Tk display")
def test_runtime_failure_is_visible_and_model_status_retries(tmp_path, server, monkeypatch):
    core = DesktopCore(tmp_path / "data", tmp_path / "absent.toml")
    core.model("connect", runtime="ollama", url=server.url, model="first", gguf=None)

    def unavailable(*_args):
        raise ModelError("Fixture runtime unavailable")

    monkeypatch.setattr("skevro.startup.models", unavailable)
    root = tk.Tk()
    app = Application(root, core)
    try:
        wait_for_ui(root, lambda: app.ready and "Retry" in app.model_notice.cget("text"))
        assert any("Fixture runtime unavailable" in line for line in app.console.buffers["Diagnostics"])
        app.model_notice.invoke()
        wait_for_ui(root, lambda: app.pending is None)
        assert app.space == "Systems"
        assert app.model_notice.cget("text") == "Model listed · View status"
        assert not state(core.data).get("last_test")
    finally:
        app.close()
