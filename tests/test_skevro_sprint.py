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
