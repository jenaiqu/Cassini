"""Desktop fault injection against disposable profiles."""
import os
import sqlite3
import threading
import tkinter as tk
from pathlib import Path

import pytest

from cassini.runtime import Quasar
from skevro.app import Application
from skevro.core import DesktopCore
from skevro.session import load_layout, save_layout, single_instance
from test_skevro import press, wait_for_ui

pytestmark = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"),
                                reason="Native desktop tests need a display")


def test_close_during_first_send_restores_committed_conversation(tmp_path, monkeypatch):
    backend = DesktopCore(tmp_path / "data", tmp_path / "config.toml")
    backend.diagnostics()
    layout = backend.data / "skevro-layout.json"
    save_layout(layout, {"onboarded": True, "reduced": True})
    allow_finish = threading.Event()

    def send(message, conversation):
        assert allow_finish.wait(5)
        return real_send(message, conversation)

    real_send = backend.send
    monkeypatch.setattr(backend, "send", send)
    root = tk.Tk()
    app = Application(root, backend)
    try:
        wait_for_ui(root, lambda: app.ready and app.pending is None)
        prompt = app.frames["Core"].nametowidget(str(find_prompt(app.frames["Core"])))
        prompt.insert(0, "Persist this conversation")
        assert press(app.frames["Core"], "Send")
        app.close()
        allow_finish.set()
        wait_for_ui(root, lambda: app.pending is None)
        saved, = backend.conversations()
        assert load_layout(layout)["conversation"] == saved["id"]
    finally:
        allow_finish.set()
        if not app.closing:
            app.close()


def find_prompt(parent):
    from tkinter import ttk

    for child in parent.winfo_children():
        if isinstance(child, ttk.Entry) and not isinstance(child, ttk.Combobox):
            return child
        if match := find_prompt(child):
            return match
    return None


def test_startup_reports_real_sqlite_lock_and_retries(tmp_path):
    backend = DesktopCore(tmp_path / "data", tmp_path / "config.toml")
    backend.diagnostics()
    with sqlite3.connect(backend.data / "usage.db") as writer:
        writer.execute("BEGIN IMMEDIATE")
        root = tk.Tk()
        app = Application(root, backend)
        try:
            wait_for_ui(root, lambda: app.boot.retry is not None, timeout=8)
            assert "busy" in app.boot.message.cget("text").lower()
            writer.rollback()
            app.boot.retry.invoke()
            wait_for_ui(root, lambda: app.ready)
        finally:
            app.close()
    with Quasar(backend.data) as runtime:
        assert runtime.conversations() == []


def test_unsafe_lock_object_is_rejected(tmp_path):
    if os.name != "posix":
        pytest.skip("POSIX lock file fixture")
    lock = tmp_path / "skevro.lock"
    original = tmp_path / "original"
    original.write_text("keep", encoding="utf-8")
    os.link(original, lock)
    with pytest.raises(OSError, match="lock"):
        with single_instance(Path(tmp_path)):
            pytest.fail("Linked lock file was accepted.")
    assert original.read_text(encoding="utf-8") == "keep"


def test_failed_send_retains_draft_and_releases_ui(tmp_path, monkeypatch):
    backend = DesktopCore(tmp_path / "data", tmp_path / "config.toml")
    backend.diagnostics()
    save_layout(backend.data / "skevro-layout.json", {"onboarded": True, "reduced": True})
    root = tk.Tk()
    app = Application(root, backend)
    errors = []
    monkeypatch.setattr(app, "alert", errors.append)

    def fail(*_):
        raise OSError("internal paths should not be displayed")

    monkeypatch.setattr(backend, "send", fail)
    try:
        wait_for_ui(root, lambda: app.ready and app.pending is None)
        prompt = find_prompt(app.frames["Core"])
        prompt.insert(0, "Retain my draft")
        assert press(app.frames["Core"], "Send")
        wait_for_ui(root, lambda: app.pending is None)
        assert prompt.get() == "Retain my draft"
        assert errors == ["Local storage is unavailable. Check the data folder and its access permissions."]
    finally:
        app.close()


def test_console_holds_scrollback_and_freezes_filter_while_paused(tmp_path):
    root = tk.Tk()
    app = Application(root, DesktopCore(tmp_path / "data", tmp_path / "config.toml"))
    try:
        wait_for_ui(root, lambda: app.ready)
        console = app.console
        view = console.views["Events"]
        for number in range(500):
            console.append("Events", f"line {number}")
        wait_for_ui(root, lambda: "line 499" in view.get("1.0", "end"))
        assert len(console.buffers["Events"]) == 140
        view.yview_moveto(0)
        view.tag_add("sel", "1.0", "1.end")
        console.append("Events", "first incoming")
        root.update()
        assert view.tag_ranges("sel")
        assert "first incoming" not in view.get("1.0", "end")
        console.pause()
        console.append("Events", "while paused")
        console.search.set("paused")
        assert "while paused" not in view.get("1.0", "end")
        console.pause()
        assert "while paused" in view.get("1.0", "end")
    finally:
        app.close()


def test_audit_backlog_pages_in_order_and_console_metadata_is_redacted(tmp_path):
    from skevro.activity import audit_line, model_summary

    backend = DesktopCore(tmp_path / "data", tmp_path / "config.toml")
    with Quasar(backend.data) as runtime:
        for number in range(30):
            runtime.operations.propose(f"{number:032x}", "math.multiply", {"a": number, "b": 1}, project="atlas")
        owner = runtime.operations.owner
    first = backend.events("atlas", owner=owner, after=0)
    second = backend.events("atlas", owner=owner, after=first[-1]["seq"])
    assert len(first) == 25 and len(second) == 5
    assert [row["seq"] for row in first + second] == list(range(1, 31))
    unsafe = dict(first[0], kind="path and credentials", job="sensitive contents")
    line = audit_line(unsafe, history=False)
    assert "Live · Core audit #1  other" in line and "sensitive" not in line and "credentials" not in line
    assert model_summary({"state": "selected", "primary": {"path": "secret"}}) == dict(
        selected=True, connection="unknown", available=None, loaded=None, configuration_error=False)


def test_layout_geometry_restores_visible_position_or_recenters():
    from skevro.session import checked_layout, window_geometry

    saved = checked_layout({"geometry": "850x575", "position": [32, 28]})
    assert window_geometry(saved, 1920, 1080) == "850x575+32+28"
    assert window_geometry(saved, 860, 600) == "850x548"
    assert checked_layout({"geometry": "100x100", "position": ["8", False]})["geometry"] == "1120x760"
    assert checked_layout({"position": [-900, 4]})["position"] is None


def test_transcript_append_preserves_selection_and_trims_visible_history():
    from skevro.widgets import append_text, show, text_box, theme

    root = tk.Tk()
    try:
        theme(root)
        widget = text_box(root)
        original = "\n".join("Earlier message " + str(i) for i in range(100))
        show(widget, original)
        root.update_idletasks()
        widget.yview_moveto(.4)
        widget.tag_add("sel", "45.0", "45.end")
        before = widget.index("@0,0")
        first = widget.get("sel.first", "sel.last")
        append_text(widget, "\nNew response", limit=60000)
        assert widget.get("sel.first", "sel.last") == first
        assert widget.index("@0,0") == before
        append_text(widget, "x" * 50, limit=100)
        assert len(widget.get("1.0", "end-1c")) == 100
    finally:
        root.destroy()
