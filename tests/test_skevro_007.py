"""Desktop regressions for the 0.0.7 workstation."""
import os
import tkinter as tk

import pytest

from cassini.runtime import Quasar
from skevro.code_view import language, spans
from skevro.core import DesktopCore
from skevro.editor import Editor
from skevro.session import checked_layout
from skevro.systems import model_report, resource_text
from skevro.transcript import Transcript, clock_label, formatted_blocks
from skevro.widgets import theme

native = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="Requires native Tk")


def test_markup_keeps_original_code_and_bounds_highlighting():
    source = "## Example\n```Python hint\nprint(1) # value\n```\nEnd"
    assert list(formatted_blocks(source)) == [
        ("body", "## Example\n", ""), ("code", "print(1) # value\n", "python"), ("body", "End", "")]
    assert language("invalid/format") == ""
    assert [tag for tag, *_ in spans("if value == 1: # comment", "python")] == ["keyword", "number", "comment"]
    assert list(spans("return " * 2500, "python")) == []


def test_real_timestamps_are_read_from_conversation_events(tmp_path):
    core = DesktopCore(tmp_path / "data", tmp_path / "missing.toml")
    with Quasar(core.data) as runtime:
        key = runtime._store.create(None).id
        turn = runtime._store.start(key, "Fixture")
        runtime._store.finish(key, turn, reply="Stored")
    record, = core.turns(key)
    assert record["reply"] == "Stored"
    assert record["requested_at"] <= record["finished_at"]
    assert clock_label(record["requested_at"]).endswith("UTC")
    assert clock_label("2025-10-09T07:28:01-05:00") == "12:28 UTC"


def test_inspector_width_and_resource_labels():
    assert checked_layout(dict(inspector_width=-90))["inspector_width"] == 190
    assert checked_layout(dict(inspector_width=225))["inspector_width"] == 225
    result = resource_text(dict(cpu_percent=None, sampled_utc="2026-12-09T10:45:00+00:00", logical_processors=12))
    assert "on demand" in result and "Unavailable" in result and "12" in result
    model = model_report(dict(primary=dict(model="fixture", runtime="ollama", profile="standard"),
                              available=True, loaded=None, connection="reachable"))
    assert "Listed   Yes" in model and "Resident   Unknown" in model


@native
def test_multiline_editor_and_exact_copy():
    root = tk.Tk()
    try:
        theme(root)
        editor = Editor(root, lambda: None)
        editor.set("first line\n  second line")
        assert editor.expanded
        editor.collapse()
        assert editor.expanded and editor.read() == "first line\n  second line"
        editor.set("one line")
        editor.collapse()
        assert not editor.expanded and editor.quick.get() == "one line"
        transcript = Transcript(root)
        transcript.add("Quasar", "## Response\n```python\nprint(1)\n```\n[Output limit]",
                       copy_text="## Response\n```python\nprint(1)\n```")
        assert "## Response" not in transcript.view.get("1.0", "end")
        assert "python  ·  Open code / copy" in transcript.view.get("1.0", "end")
        transcript.copy("message-1")
        assert root.clipboard_get() == "## Response\n```python\nprint(1)\n```"
        transcript.copy("code-1-1")
        assert root.clipboard_get() == "print(1)\n"
    finally:
        root.destroy()
