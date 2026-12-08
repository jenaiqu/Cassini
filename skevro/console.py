"""Bounded technical console with explicit event and historical replay sources."""
from collections import deque
import tkinter as tk
from tkinter import ttk

from skevro.widgets import button, show, text_box

# Reviewed public source excerpts from runtime_context.py and op_contracts.py.
REPLAY = (
    "cassini/runtime_context.py  •  historical source excerpt",
    "def capacity(turn: Interaction, limits: Sequence[int | None]) -> int:",
    "    required = estimate_tokens(_request(turn))",
    "    viable = [limit for limit in limits if limit is not None and limit >= required]",
    "    if not viable and None not in limits:",
    '        raise RuntimeError("No available model target has enough estimated context capacity.")',
    "cassini/op_contracts.py  •  historical source excerpt",
    "class OperationError(KnowledgeError):",
    "    pass",
)


class Console:
    def __init__(self, parent, app, initial):
        self.app = app
        self.paused = False
        self.offset = 0
        self.snapshot = None
        self.render_pending = False
        self.buffers = {name: deque(maxlen=140) for name in ("Events", "Code", "Terminal", "Diagnostics")}
        controls = ttk.Frame(parent)
        controls.pack(fill="x")
        self.pause_button = button(controls, "Pause", self.pause)
        button(controls, "Copy", self.copy)
        button(controls, "Latest", self.render)
        button(controls, "Hide", self.app.toggle_console, "right")
        button(controls, "Dock", self.app.move_console, "right")
        ttk.Label(controls, text="Filter").pack(side="left", padx=(9, 4))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.render())
        ttk.Entry(controls, textvariable=self.search, width=12).pack(side="left")
        self.tabs = ttk.Notebook(parent)
        self.tabs.pack(fill="both", expand=True)
        self.views = {name: self._tab(name) for name in self.buffers}
        self.tabs.select(list(self.views).index(initial))
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.app.after(600, self.advance)

    def _tab(self, name):
        panel = ttk.Frame(self.tabs, padding=(0, 4))
        self.tabs.add(panel, text=name)
        if name == "Terminal":
            toolbar = ttk.Frame(panel)
            toolbar.pack(fill="x")
            verbs = ("version", "status", "model status")
            action = ttk.Combobox(toolbar, values=verbs, state="readonly", width=16)
            action.set(verbs[0])
            action.pack(side="left", padx=(0, 5))
            button(toolbar, "Run", lambda: self.app.terminal(action.get()))
        return text_box(panel, height=6)

    def current(self):
        return self.tabs.tab(self.tabs.select(), "text")

    def _tab_changed(self, _event):
        self.render()
        self.app.schedule_save()

    def append(self, name, value):
        self.buffers[name].append(value[:1600])
        if not self.paused and name == self.current() and not self.render_pending:
            self.render_pending = True
            self.app.after(0, self._flush)

    def _flush(self):
        self.render_pending = False
        view = self.views[self.current()]
        if not self.paused and view.yview()[1] >= .999 and not view.tag_ranges("sel"):
            self.render()

    def render(self):
        name = self.current()
        query = self.search.get().casefold()
        prefix = "Historical source replay · no live execution\n\n" if name == "Code" else ""
        visible = self.snapshot if self.paused else self.buffers
        show(self.views[name], prefix + "\n".join(line for line in visible[name] if query in line.casefold()))
        self.views[name].see("end")

    def advance(self):
        root = self.app.root
        if (not self.paused and self.app.console_visible and self.current() == "Code"
                and root.state() == "normal" and root.focus_displayof() is not None
                and not self.app.preferences["reduced"]):
            self.append("Code", REPLAY[self.offset % len(REPLAY)])
            self.offset += 1
        self.app.after(600, self.advance)

    def pause(self):
        self.paused = not self.paused
        self.pause_button.configure(text="Resume" if self.paused else "Pause")
        self.snapshot = {name: tuple(lines) for name, lines in self.buffers.items()} if self.paused else None
        if not self.paused:
            self.render()

    def copy(self):
        view = self.views[self.current()]
        value = view.get("sel.first", "sel.last") if view.tag_ranges("sel") else view.get("1.0", "end-1c")
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(value)
