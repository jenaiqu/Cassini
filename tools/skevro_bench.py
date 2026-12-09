"""Run with python -m tools.skevro_bench on a host with a Tk display."""
import json
import platform
import sqlite3
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time, sleep

from cassini.runtime import Quasar
from skevro.app import Application
from skevro.core import DesktopCore
from skevro.transcript import Transcript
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
            reply = f"Fixture answer {i} " * 50
            if i == 39:
                reply += "\n```python\n" + "print('fixture response')\n" * 3500 + "```"
            runtime._store.finish(conversation, turn, reply=reply)
    turns = backend.turns(conversation)
    window = tk.Toplevel(root)
    window.geometry("800x550")
    view = Transcript(window)
    root.update_idletasks()

    def render():
        view.reset(turns)
        root.update_idletasks()

    renders = [timed(render) for _ in range(5)]
    characters = len(view.view.get("1.0", "end-1c"))
    memory = rss()
    window.destroy()
    return dict(conversation_render_ms=renders, conversation_render_chars=characters,
                render_rss=memory, console_500_ms=timed(lambda: burst(app, 500)),
                console_2000_ms=timed(lambda: burst(app, 2000)),
                panel_20_cycles_ms=timed(lambda: cycle_panels(app)),
                conversation_query_ms=[timed(lambda: backend.turns(conversation)) for _ in range(5)],
                workspace_switch_ms=timed(lambda: switch(app)))


def burst(app, count):
    app.console.tabs.select(0)
    app.root.update()
    for index in range(count):
        app.console.append("Events", f"Fixture {count}/{index} " + "x" * 100)
    view = app.console.views["Events"]
    pump(app.root, lambda: f"Fixture {count}/{count-1} " in view.get("1.0", "end"))
    app.root.update_idletasks()


def cycle_panels(app):
    for _ in range(20):
        app.toggle_console()
        app.root.update()
        app.toggle_console()
        app.root.update()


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


def ready_at(profile):
    root = tk.Tk()
    app = Application(root, DesktopCore(profile / "data", profile / "unused.toml"))
    pump(root, lambda: app.ready)
    print(perf_counter(), flush=True)
    app.close()


def process_startup(profile):
    samples = []
    for _ in range(6):
        start = perf_counter()
        child = subprocess.run([sys.executable, "-m", "tools.skevro_bench", "--ready", str(profile)],
                               check=True, capture_output=True, text=True, timeout=20)
        samples.append(round((float(child.stdout) - start) * 1000, 2))
    return samples


def main():
    with TemporaryDirectory() as temp:
        path = Path(temp)
        backend = DesktopCore(path / "data", path / "unused.toml")
        startup, closes = [], []
        processes = process_startup(path / "processes")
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
                          process_startup_ms=processes, startup_ms=startup, close_ms=closes,
                          **measurements), sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--ready":
        ready_at(Path(sys.argv[2]))
    else:
        main()
