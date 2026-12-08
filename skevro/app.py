"""Native desktop shell. One worker thread owns desktop Core calls."""
import json
import sqlite3
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import strftime
from tkinter import messagebox, ttk

from cassini import __version__
from cassini.config import ConfigError, ModelError
from cassini.knowledge_types import KnowledgeError
from cassini.op_store import transient_contention
from cassini.runtime_contracts import RuntimeError as CoreError
from skevro.activity import audit_line, model_summary
from skevro.boot import Boot
from skevro.console import Console
from skevro.core import DesktopCore
from skevro.docking import Dock
from skevro.session import AlreadyOpen, WORKSPACES, load_layout, save_layout, single_instance, window_geometry
from skevro.systems import Systems
from skevro.widgets import button, nav_icon, theme
from skevro.workspaces import core, knowledge, operations, projects


class Application:
    def __init__(self, root: tk.Tk, backend: DesktopCore):
        self.root, self.core = root, backend
        self.layout_path = backend.data / "skevro-layout.json"
        self.preferences = load_layout(self.layout_path)
        self.conversation = self.preferences["conversation"]
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="quasar")
        self.pending = None
        self.closing = False
        self.events_seen = {}
        self.event_scope = None
        self.space = self.preferences["space"]
        self.frames = {}
        self.ready = False
        self.timers = set()
        self.save_scheduled = False
        root.title("SKEVRO")
        root.geometry(window_geometry(self.preferences, root.winfo_screenwidth(), root.winfo_screenheight()))
        root.minsize(850, 575)
        theme(root, self.preferences["compact"])
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-k>", lambda _: self.palette())
        root.bind("<Control-grave>", lambda _: self.toggle_console())
        root.bind("<Control-Shift-M>", lambda _: self.maximize_console())
        for index, name in enumerate(WORKSPACES, 1):
            root.bind(f"<Alt-Key-{index}>", lambda _, target=name: self.navigate(target))
        self.boot = Boot(self)

    def _started(self, result):
        self.boot.panel.destroy()
        self._shell()
        self.ready = True
        self.console.append("Events", f"{strftime('%H:%M:%S')}  Quasar Core opened local SQLite storage.")
        self.console.append("Diagnostics", json.dumps(result, ensure_ascii=False))
        self.navigate(self.space if self.preferences["onboarded"] else "Systems")
        self.after(4500, self._watch)

    def _shell(self):
        header = ttk.Frame(self.root, padding=(14, 7))
        header.pack(fill="x")
        ttk.Label(header, text="SKEVRO", style="Brand.TLabel").pack(side="left")
        ttk.Label(header, text="QUASAR CORE", style="Muted.TLabel").pack(side="left", padx=18)
        button(header, "Commands  Ctrl+K", self.palette, "right")
        self.status = ttk.Label(header, text="Local Core ready")
        self.status.pack(side="right", padx=13)
        footer = ttk.Frame(self.root, padding=(13, 5))
        footer.pack(side="bottom", fill="x")
        ttk.Label(footer, text="Layouts", style="Muted.TLabel").pack(side="left", padx=(0, 10))
        for label, target in (("Core", "Core"), ("Engineering", "Operations"), ("Research", "Knowledge")):
            button(footer, label, lambda name=target: self.preset(name))
        self.dock = Dock(self.root, self, self.preferences)
        self.console = Console(self.dock.console, self, self.preferences["tab"])
        body = self.dock.body
        nav = ttk.Frame(body, padding=(10, 18))
        nav.pack(side="left", fill="y")
        self.nav_icons = [nav_icon(self.root, index) for index in range(len(WORKSPACES))]
        for icon, name in zip(self.nav_icons, WORKSPACES, strict=True):
            ttk.Button(nav, text=name, image=icon, compound="left", width=13,
                       command=lambda target=name: self.navigate(target)).pack(fill="x", pady=3)
        ttk.Button(nav, text="Console", command=self.toggle_console).pack(fill="x", pady=(18, 0))
        self.workspace = ttk.Frame(body, padding=(18, 15))
        self.workspace.pack(side="left", fill="both", expand=True)

    def navigate(self, name):
        if not self.ready or name not in WORKSPACES:
            return
        for frame in self.frames.values():
            frame.pack_forget()
        if name not in self.frames:
            frame = self.frames[name] = ttk.Frame(self.workspace)
            builders = dict(Core=core, Operations=operations, Knowledge=knowledge, Projects=projects, Systems=Systems)
            builders[name](self, frame)
        self.frames[name].pack(fill="both", expand=True)
        self.space = name
        self.schedule_save()

    def preset(self, name):
        self.navigate(name)
        if not self.console_visible:
            self.toggle_console()
        self.console.tabs.select({"Core": 0, "Operations": 0, "Knowledge": 2}[name])

    def palette(self):
        if not self.ready:
            return
        window = tk.Toplevel(self.root, bg="#000000")
        window.title("SKEVRO commands")
        window.transient(self.root)
        window.bind("<Escape>", lambda _: window.destroy())
        panel = ttk.Frame(window, padding=15)
        panel.pack(fill="both", expand=True)
        for index, name in enumerate(WORKSPACES):
            item = button(panel, name, lambda target=name: (self.navigate(target), window.destroy()))
            if index == 0:
                item.focus_set()
        button(panel, "Toggle console", lambda: (self.toggle_console(), window.destroy()))

    @property
    def console_visible(self):
        return self.ready and self.dock.visible

    def toggle_console(self):
        if self.ready:
            self.dock.toggle()
            self.save()

    def move_console(self):
        if self.ready:
            self.dock.move()
            self.save()

    def maximize_console(self):
        if self.ready:
            self.dock.maximize()

    def set_preference(self, key, value):
        self.preferences[key] = value
        theme(self.root, self.preferences["compact"])
        self.save()

    def schedule_save(self):
        if self.ready and not self.closing and not self.save_scheduled:
            self.save_scheduled = True
            self.after(250, self._save_scheduled)

    def _save_scheduled(self):
        self.save_scheduled = False
        if not self.closing:
            self.save()

    def save(self):
        if not self.ready:
            return
        self.dock.remember()
        layout = dict(self.preferences, space=self.space, tab=self.console.current(), conversation=self.conversation,
                      console=self.console_visible, geometry=f"{self.root.winfo_width()}x{self.root.winfo_height()}",
                      position=(self.root.winfo_x(), self.root.winfo_y()))
        try:
            save_layout(self.layout_path, layout)
        except OSError:
            self.status.configure(text="Could not save workspace layout")

    def run(self, label, operation, complete, *, quiet=False, failure=None, retain=None):
        if self.pending is not None or self.closing:
            if self.ready and not quiet:
                self.status.configure(text="Wait for the current request to finish")
            return False
        if self.ready and not quiet:
            if not self.console_visible:
                self.toggle_console()
            self.status.configure(text=f"{label}…")
            self.console.append("Events", f"{strftime('%H:%M:%S')}  Desktop · {label} requested")
        self.pending = self.executor.submit(operation)
        self.after(30, self._poll, label, complete, failure, quiet, retain)
        return True

    def _poll(self, label, complete, failure, quiet, retain):
        if not self.pending.done():
            self.after(30, self._poll, label, complete, failure, quiet, retain)
            return
        future, self.pending = self.pending, None
        if self.closing:
            try:
                if retain and not future.cancelled() and future.exception() is None:
                    retain(future.result())
                    self.save()
            finally:
                self.destroy()
            return
        try:
            result = future.result()
        except (ModelError, CoreError, KnowledgeError) as exc:
            self._error(label, str(exc), failure)
        except ConfigError:
            self._error(label, "The provider configuration could not be loaded.", failure)
        except (OSError, sqlite3.Error) as exc:
            message = ("Local storage is busy. Wait for the other Quasar operation, then retry."
                       if transient_contention(exc) else
                       "Local storage is unavailable. Check the data folder and its access permissions.")
            self._error(label, message, failure)
        except Exception:
            self._error(label, "The Core request could not complete.", failure)
        else:
            if self.ready and not quiet:
                failed = isinstance(result, dict) and bool(result.get("error") or result.get("persistence_error"))
                effect = "reported an issue" if failed else "finished"
                self.status.configure(text=f"{label} {effect}")
                self.console.append("Events", f"{strftime('%H:%M:%S')}  Desktop · {label} {effect}")
            if retain:
                retain(result)
            complete(result)

    def _error(self, label, message, failure):
        if failure:
            failure(message)
        elif self.ready:
            self.status.configure(text=f"{label} failed")
            self.console.append("Diagnostics", f"{strftime('%H:%M:%S')}  Desktop · {label} failed. See the error dialog.")
            self.alert(message)

    def alert(self, message):
        messagebox.showerror("SKEVRO", message, parent=self.root)

    def watch_events(self, project, owner, events):
        self.event_scope = (project, owner)
        if project not in self.events_seen:
            self.record_events(project, reversed(events), history=True)

    def _watch(self):
        if self.closing:
            return
        if (self.event_scope and self.console_visible and self.console.current() == "Events"
                and self.root.state() == "normal"):
            scope, owner = self.event_scope
            after = self.events_seen.get(scope, 0)
            self.run("Read audit events", lambda: self.core.events(scope, owner=owner, after=after),
                     lambda events: self.record_events(scope, events), quiet=True, failure=lambda _: None)
        self.after(4500, self._watch)

    def record_events(self, scope, events, *, history=False):
        last = self.events_seen.get(scope, 0)
        for event in events:
            if event["seq"] > last:
                self.console.append("Events", audit_line(event, history=history))
                last = event["seq"]
        self.events_seen[scope] = last

    def terminal(self, action):
        commands = {"version": lambda: {"core_version": __version__}, "status": self.core.diagnostics,
                    "model status": lambda: model_summary(self.core.model("status"))}
        if action in commands:
            self.run(f"Terminal {action}", commands[action], lambda value: self.console.append(
                "Terminal", json.dumps(value, ensure_ascii=False)))

    def after(self, delay, callback, *args):
        def run():
            self.timers.discard(timer)
            callback(*args)

        timer = self.root.after(delay, run)
        self.timers.add(timer)

    def destroy(self):
        for timer in self.timers:
            self.root.after_cancel(timer)
        self.timers.clear()
        self.root.destroy()

    def close(self):
        if self.closing:
            return
        self.save()
        self.closing = True
        self.executor.shutdown(wait=False, cancel_futures=True)
        if self.pending is None:
            self.destroy()
        else:
            label = self.status if self.ready else self.boot.message
            label.configure(text="Closing after the active Core request finishes…")


def main() -> None:
    home = Path.home() / ".quasar"
    root = tk.Tk()
    try:
        with single_instance(home / "data"):
            application = Application(root, DesktopCore(home / "data", home / "cassini.toml"))
            try:
                root.mainloop()
            finally:
                application.executor.shutdown(wait=True, cancel_futures=True)
    except (AlreadyOpen, OSError) as exc:
        root.withdraw()
        messagebox.showerror("SKEVRO", str(exc), parent=root)
        root.destroy()
