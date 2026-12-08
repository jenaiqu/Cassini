"""SKEVRO uses Quasar's real services with temporary stores and a loopback fixture."""
import os
from time import monotonic, sleep

import pytest

from cassini.knowledge_types import KnowledgeError
from cassini.model_settings import state
from cassini.runtime import Quasar
from skevro.core import DesktopCore
from skevro.session import AlreadyOpen, load_layout, save_layout, single_instance
from test_local_model_manager import server as server  # noqa: F401


@pytest.fixture
def backend(tmp_path):
    return DesktopCore(tmp_path / "data", tmp_path / "unconfigured.toml")


def test_model_setup_then_chat_persists_across_desktop_sessions(backend, server):
    assert backend.diagnostics()["core"] == "ready"
    assert backend.model("status")["state"] == "disconnected"
    discovered = backend.model("discover", runtime="ollama", url=server.url)
    assert discovered["models"] == ["first", "second"]
    backend.model("connect", runtime="ollama", url=server.url, model="first", gguf=None)
    assert backend.model("test", prompt="Test response")["state"] == "verified"
    turn = backend.send("Hello SKEVRO", None)
    assert turn["response"]["text"] == "reply from first"
    resumed = DesktopCore(backend.data, backend.config)
    found, = resumed.conversations()
    assert found["id"] == turn["conversation_id"]
    assert resumed.turns(found["id"])[-1]["request"] == "Hello SKEVRO"
    backend.model("disconnect")
    assert backend.send("Missing model", found["id"])["error"] == "no_free_target"
    assert not state(backend.data).get("active")


def test_inspect_stored_knowledge_job_mission_and_scope(backend):
    with Quasar(backend.data) as runtime:
        source = runtime.knowledge.store.create("source", "Fixture source", project="atlas")
        claim = runtime.knowledge.store.create("claim", "Fixture evidence", project="atlas", source_id=source.id)
        runtime.knowledge.link(claim.id, "derived_from", source.id, project="atlas")
        from cassini.missions import Missions

        ops = runtime.operations
        job = ops.propose("a" * 32, "math.multiply", {"a": 6, "b": 7}, project="atlas")
        ops.submit(job["id"], project="atlas")
        ops.run(job["id"], project="atlas")
        mission = Missions(ops).create("atlas", "Fixture mission", "Read evidence",
                                       [{"cap": "knowledge.evidence", "args": {"entity": claim.id}}])
    assert backend.knowledge("evidence", "atlas")[0]["id"] == claim.id
    inspected = backend.inspect_knowledge(claim.id, "atlas")
    assert inspected["provenance"]["source"]["id"] == source.id
    assert inspected["edges"][0]["relation"] == "derived_from"
    assert backend.knowledge("evidence", "other") == []
    with pytest.raises(KnowledgeError):
        backend.inspect_job("other", job["id"])
    operations = backend.operations("atlas")
    assert operations["scheduler"]["automatic"] == 0
    assert operations["jobs"][0]["result"] == {"value": 42}
    assert operations["events"][0]["kind"] == "completed"
    assert backend.inspect_job("atlas", job["id"])["audit"][0]["kind"] == "completed"
    assert backend.projects("atlas")["missions"][0]["id"] == mission["id"]
    assert backend.inspect_mission("atlas", mission["id"])["checkpoints"] == []


@pytest.mark.parametrize("action", ["launch", "approve", "shell", "renew", "warm"])
def test_desktop_has_no_model_escape_hatch(backend, action):
    with pytest.raises(ValueError, match="Unsupported desktop"):
        backend.model(action)


def test_layout_corruption_recovery_and_single_instance(tmp_path):
    layout = tmp_path / "skevro-layout.json"
    layout.write_text('{"space": {"bad": true}, "geometry": "0x0", "tab": []}', encoding="utf-8")
    assert load_layout(layout)["space"] == "Core"
    assert load_layout(layout)["geometry"] == "1120x760"
    save_layout(layout, dict(space="Knowledge", tab="Code", onboarded=True, split=375))
    restored = load_layout(layout)
    assert (restored["space"], restored["tab"], restored["split"]) == ("Knowledge", "Code", 375)
    with single_instance(tmp_path):
        with pytest.raises(AlreadyOpen):
            with single_instance(tmp_path):
                pytest.fail("Duplicate instance acquired the same profile.")
    with single_instance(tmp_path):
        assert not list(tmp_path.glob("tmp*"))


def test_native_shell_boot_and_restore(backend, server, monkeypatch):
    if os.name != "nt" and not os.environ.get("DISPLAY"):
        pytest.skip("This native widget test needs a display.")
    import tkinter as tk

    from skevro.app import Application

    real_call = backend.model

    def local_call(action, **values):
        if action in ("discover", "connect"):
            values["url"] = server.url
        return real_call(action, **values)

    monkeypatch.setattr(backend, "model", local_call)
    root = tk.Tk()
    app = Application(root, backend)
    try:
        wait_for_ui(root, lambda: app.ready)
        assert app.space == "Systems"
        assert "opened local SQLite storage" in app.console.buffers["Events"][0]
        assert press(app.frames["Systems"], "Discover")
        wait_for_ui(root, lambda: app.pending is None)
        assert press(app.frames["Systems"], "Use model")
        wait_for_ui(root, lambda: app.pending is None)
        assert press(app.frames["Systems"], "Test")
        wait_for_ui(root, lambda: app.pending is None)
        assert state(backend.data)["last_test"]["state"] == "verified"
        app.navigate("Knowledge")
        app.console.tabs.select(1)
        app.preferences["onboarded"] = True
        app.save()
        assert load_layout(app.layout_path)["space"] == "Knowledge"
        assert load_layout(app.layout_path)["tab"] == "Code"
        app.move_console()
        root.update()
        assert load_layout(app.layout_path)["dock"] == "right"
        assert app.console.current() == "Code"
        app.toggle_console()
        assert not app.console_visible
        app.toggle_console()
        assert app.console_visible
        for i in range(500):
            app.console.append("Events", f"fixture {i}")
        assert len(app.console.buffers["Events"]) == 140
    finally:
        app.close()


def wait_for_ui(root, ready, *, timeout=5):
    deadline = monotonic() + timeout
    while not ready() and monotonic() < deadline:
        root.update()
        sleep(.01)
    assert ready()


def press(parent, label):
    from tkinter import ttk

    for child in parent.winfo_children():
        if isinstance(child, ttk.Button) and child.cget("text") == label:
            child.invoke()
            return True
        if press(child, label):
            return True
    return False


def test_desktop_lock_releases_after_process_death(tmp_path):
    import subprocess
    import sys

    script = """import sys, time
from pathlib import Path
from skevro.session import single_instance
with single_instance(Path(sys.argv[1])):
    print("held", flush=True)
    time.sleep(20)
"""
    with subprocess.Popen([sys.executable, "-c", script, str(tmp_path)], stdout=subprocess.PIPE,
                          text=True) as process:
        try:
            assert process.stdout.readline() == "held\n"
            with pytest.raises(AlreadyOpen), single_instance(tmp_path):
                pytest.fail("A different process held the same desktop lock.")
        finally:
            process.kill()
            process.wait(timeout=5)
    with single_instance(tmp_path):
        assert tmp_path.is_dir()


def test_native_startup_failure_can_retry(backend, monkeypatch):
    if os.name != "nt" and not os.environ.get("DISPLAY"):
        pytest.skip("This native widget test needs a display.")
    import sqlite3
    import tkinter as tk

    from skevro.app import Application

    open_core = backend.diagnostics
    calls = []

    def busy_once():
        calls.append(True)
        if len(calls) == 1:
            raise sqlite3.OperationalError("locked fixture")
        return open_core()

    monkeypatch.setattr(backend, "diagnostics", busy_once)
    root = tk.Tk()
    app = Application(root, backend)
    try:
        wait_for_ui(root, lambda: app.boot.retry is not None)
        assert "Core startup failed" in app.boot.message.cget("text")
        app.boot.retry.invoke()
        wait_for_ui(root, lambda: app.ready)
        assert len(calls) == 2
    finally:
        app.close()
