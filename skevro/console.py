"""Bounded technical console with explicit event and historical replay sources."""
from collections import deque
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

from skevro.activity import entry_metadata
from skevro.motion import Motion
from skevro.widgets import AMBER, AQUA, MUTED, ROSE, button, text_box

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
        self.snapshot = None
        self.render_pending = False
        self.following = {}
        self.buffers = {name: deque(maxlen=140) for name in ("Events", "Code", "Terminal", "Diagnostics")}
        self._controls(parent)
        self.motion = Motion(app.after, lambda: app.preferences["reduced"])
        self.tabs = ttk.Notebook(parent)
        self.tabs.pack(fill="both", expand=True)
        self.views = {name: self._tab(name) for name in self.buffers}
        self.tabs.select(list(self.views).index(initial))
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.buffers["Code"].extend(REPLAY)
        self.visible = {}
        self.render()

    def _controls(self, parent):
        bar = ttk.Frame(parent, padding=(0, 0, 0, 4))
        bar.pack(fill="x")
        actions, filters = ttk.Frame(bar), ttk.Frame(bar)
        actions.pack(side="right")
        filters.pack(side="left", fill="x", expand=True)
        self.pause_button = button(actions, "Pause", self.pause, style="Quiet.TButton")
        button(actions, "Latest", self.render, style="Quiet.TButton")
        options = ttk.Menubutton(actions, text="Options")
        options.pack(side="left")
        menu = tk.Menu(options, tearoff=False)
        for label, action in (("Details", self.details), ("Copy", self.copy), ("Export visible log", self.export),
                              ("Move console", self.app.move_console), ("Hide console", self.app.toggle_console)):
            menu.add_command(label=label, command=action)
        options.configure(menu=menu)
        self._filters(filters)
        bar.bind("<Configure>", lambda event: self._flow_controls(event.width, actions, filters))

    def _flow_controls(self, width, actions, filters):
        side = "top" if width < 490 else "right"
        if actions.pack_info()["side"] != side:
            actions.pack_forget()
            filters.pack_forget()
            actions.pack(side=side, anchor="e")
            filters.pack(side="left", fill="x", expand=True)

    def _filters(self, parent):
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.render())
        specs = (("category", ("All sources", "Desktop", "Operations", "Diagnostics", "Reference", "Command"), 11),
                 ("severity", ("All levels", "Info", "Warning", "Error"), 9))
        for name, values, width in specs:
            control = ttk.Combobox(parent, values=values, state="readonly", width=width)
            control.current(0)
            control.pack(side="left", padx=(0, 4))
            control.bind("<<ComboboxSelected>>", lambda _: self.render())
            setattr(self, name, control)
        ttk.Label(parent, text="Search", style="Muted.TLabel").pack(side="left", padx=(0, 4))
        ttk.Entry(parent, textvariable=self.search, width=8).pack(side="left", fill="x", expand=True)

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
        view = text_box(panel, height=6, framed=False, scroll_observer=self.scrolled)
        for level, color in (("Info", MUTED), ("Warning", AMBER), ("Error", ROSE), ("Arrival", AQUA)):
            view.tag_configure(level, foreground=color)
        view.bind("<Double-Button-1>", lambda event: self.details(view.index(f"@{event.x},{event.y}")))
        return view

    def current(self):
        return self.tabs.tab(self.tabs.select(), "text")

    def scrolled(self, view):
        self.following[view] = False
        self.app.after(0, self.follow_state, view)

    def follow_state(self, view):
        self.following[view] = view.yview()[1] >= .999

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
        if not self.paused and self.following.get(view, True) and not view.tag_ranges("sel"):
            self.render(arrival=True)

    def render(self, *, arrival=False):
        self.motion.cancel()
        name = self.current()
        query = self.search.get().casefold()
        view = self.views[name]
        source, severity = self.category.get(), self.severity.get()
        records = self.snapshot if self.paused else self.buffers
        view.configure(state="normal")
        view.delete("1.0", "end")
        if name == "Code":
            view.insert("end", "Reference source excerpts\n\n", "Info")
        visible = {}
        for line in records[name]:
            category, level = entry_metadata(name, line)
            if (query in line.casefold() and source in ("All sources", category)
                    and severity in ("All levels", level)):
                index = view.index("end-1c")
                visible[int(index.split(".")[0])] = (category, level, line)
                view.insert("end", line + "\n", level)
        view.configure(state="disabled")
        view.see("end")
        self.following[view] = True
        self.visible[name] = visible
        if arrival and visible:
            row = max(visible)
            if visible[row][1] == "Info":
                self.motion.play(140, lambda fraction: self.highlight(view, row, fraction))

    def highlight(self, view, line, fraction):
        view.tag_remove("Arrival", "1.0", "end")
        if fraction < .65:
            view.tag_add("Arrival", f"{line}.0", f"{line}.end")

    def details(self, index=None):
        name = self.current()
        view = self.views[name]
        line = int(view.index(index or "insert").split(".")[0])
        selected = next((entry for row, entry in reversed(self.visible.get(name, {}).items()) if row <= line), None)
        if selected:
            category, level, text = selected
            messagebox.showinfo("Activity details", f"{category} • {level}\n\n{text}", parent=self.app.root)

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.app.root, defaultextension=".txt",
                                            filetypes=[("Text log", "*.txt")])
        if path:
            try:
                Path(path).write_text(self.views[self.current()].get("1.0", "end-1c"), encoding="utf-8")
            except OSError:
                self.app.alert("Could not save the visible activity log.")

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
