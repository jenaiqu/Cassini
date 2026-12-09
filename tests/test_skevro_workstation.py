"""Workstation regressions for the real Tk transcript and Core persistence."""
import os
import tkinter as tk

import pytest

from cassini.runtime import Quasar
from skevro.core import DesktopCore
from skevro.transcript import Transcript, blocks
from skevro.widgets import theme


def test_fences_capture_long_and_unfinished_code():
    text = "# Heading\n````python\ncode\n```\nmore\n````\nafter\n~~~\npartial"
    assert [value for kind, value in blocks(text) if kind == "code"] == ["code\n```\nmore\n", "partial"]


def test_core_history_preserves_complete_long_response(tmp_path):
    backend = DesktopCore(tmp_path / "data", tmp_path / "absent.toml")
    reply = "```python\n" + "print('fixture')\n" * 5000 + "```\nEND"
    with Quasar(backend.data) as runtime:
        conversation = runtime._store.create(None).id
        turn = runtime._store.start(conversation, "Generate code")
        runtime._store.finish(conversation, turn, reply=reply)
    assert backend.turns(conversation)[0]["reply"] == reply


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="Requires native Tk display")
def test_view_copies_full_message_and_exact_code():
    root = tk.Tk()
    try:
        theme(root)
        transcript = Transcript(root)
        code = "print('fixture')\n" * 5000
        reply = f"### Example\n```python\n{code}```\nFinished."
        transcript.add("Quasar", reply)
        assert "Finished." in transcript.view.get("1.0", "end")
        transcript.copy("message-1")
        assert root.clipboard_get() == reply
        transcript.copy("code-1-1")
        assert root.clipboard_get() == code
    finally:
        root.destroy()


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="Requires native Tk display")
def test_transcript_eviction_removes_whole_messages(monkeypatch):
    import skevro.transcript

    monkeypatch.setattr(skevro.transcript, "PAGE_CHARS", 45)
    root = tk.Tk()
    try:
        theme(root)
        transcript = Transcript(root)
        for text in ("first " * 15, "second " * 15, "third " * 15, "fourth " * 15):
            transcript.add("Quasar", text)
        assert len(transcript.messages) == 2
        rendered = transcript.view.get("1.0", "end")
        assert "first" not in rendered and "second" not in rendered
        assert "third " * 15 in rendered and "fourth " * 15 in rendered
        assert list(transcript.content) == ["message-3", "message-4"]
    finally:
        root.destroy()
