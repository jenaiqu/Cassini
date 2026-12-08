"""Run with python -m tools.skevro_bench on a host with a Tk display."""
import json
import platform
import sqlite3
import tkinter as tk
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time, sleep

from cassini.runtime import Quasar
from skevro.app import Application
from skevro.core import DesktopCore
from skevro.workspaces import _transcript
from tools.m3_runtime_bench import rss


def pump(root, until):
    deadline = perf_counter() + 10
    while not until() and perf_counter() < deadline:
        root.update()
        sleep(.002)
    if not until():
        raise TimeoutError("Desktop fixture did not become ready.")


def timed(action):
    started = perf_counter()
    action()
    return round((perf_counter() - started) * 1000, 2)


def workload(app, backend):
    root = app.root
    with Quasar(backend.data) as runtime:
        conversation = runtime._store.create(None).id
        for i in range(40):
            turn = runtime._store.start(conversation, f"Fixture question {i} " * 30)
            runtime._store.finish(conversation, turn, reply=f"Fixture answer {i} " * 50)
    turns = backend.turns(conversation)
    view = app.console.views["Terminal"]

    def render():
        view.configure(state="normal")
        view.delete("1.0", "end")
        view.insert("end", _transcript(turns))
        view.configure(state="disabled")
        root.update_idletasks()

    def burst():
        app.console.tabs.select(0)
        root.update()
        for i in range(500):
            app.console.append("Events", f"Fixture event {i:04d} " + "x" * 100)
        # Include delivery of one debounced screen update.
        pump(root, lambda: "Fixture event 0499" in app.console.views["Events"].get("1.0", "end"))
        root.update_idletasks()

    return dict(conversation_render_ms=[timed(render) for _ in range(5)],
                console_500_ms=timed(burst),
                conversation_query_ms=[timed(lambda: backend.turns(conversation)) for _ in range(5)],
                workspace_switch_ms=timed(lambda: switch(app)))


def switch(app):
    for name in ("Operations", "Knowledge", "Projects", "Systems") * 3:
        app.navigate(name)
        app.root.update_idletasks()


def idle(root):
    begun, cpu = perf_counter(), process_time()
    intervals = []
    while perf_counter() - begun < 2:
        started = perf_counter()
        root.update()
        intervals.append((perf_counter() - started) * 1000)
        sleep(.01)
    return dict(idle_cpu_ms=round((process_time() - cpu)*1000, 2), rss=rss(),
                event_loop_ms=dict(median=round(median(intervals), 3), max=round(max(intervals), 3)))


def main():
    with TemporaryDirectory() as temp:
        path = Path(temp)
        backend = DesktopCore(path / "data", path / "unused.toml")
        startup, closes = [], []
        for index in range(6):
            started = perf_counter()
            root = tk.Tk()
            app = Application(root, backend)
            pump(root, lambda: app.ready)
            root.update()
            startup.append(round((perf_counter()-started)*1000, 2))
            if index == 5:
                measurements = idle(root) | workload(app, backend)
            closes.append(timed(app.close))
    print(json.dumps(dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                          startup_ms=startup, close_ms=closes, **measurements), sort_keys=True))


if __name__ == "__main__":
    main()
