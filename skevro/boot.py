"""Startup display driven by queued Core checks and a short visual transition."""
from queue import Empty, SimpleQueue
from threading import Thread
from time import strftime
from tkinter import ttk

from skevro.brand import FRAMES, Archer
from skevro.startup import check_model, initialize
from skevro.widgets import button, show, text_box

SOURCE = ("result = backend.diagnostics()", "quick_check(backend.data / name)",
          'db.execute("PRAGMA quick_check(1)")', "selected = active(state(backend.data))",
          "legacy = backend.legacy()", "route = effective_config(None, selected)",
          "configured_provider(provider, None)", "start_probe(selected)")


class Boot:
    def __init__(self, app):
        self.app = app
        self.queue = SimpleQueue()
        self.records = []
        self.probe = None
        self.notice = None
        self.visual_done = False
        self.startup = None
        self.panel = ttk.Frame(app.root, padding=28)
        self.panel.pack(fill="both", expand=True)
        self.layout()
        self.retry = None
        self.panel.bind("<Map>", self.start_animation)
        self.open()
        self.refresh()

    def layout(self):
        self.panel.columnconfigure(0, weight=5, uniform="boot")
        self.panel.columnconfigure(1, weight=4, uniform="boot")
        self.panel.rowconfigure(0, weight=1)
        main, side = ttk.Frame(self.panel, padding=10), ttk.Frame(self.panel, padding=10)
        main.grid(row=0, column=0, sticky="nsew")
        side.grid(row=0, column=1, sticky="nsew")
        ttk.Label(main, text="SKEVRO", style="Title.TLabel").pack(anchor="w")
        controls = ttk.Frame(main)
        controls.pack(side="bottom", fill="x")
        self.message = ttk.Label(controls, text="Opening local Quasar storage…", wraplength=355)
        self.message.pack(anchor="w", pady=(6, 9))
        self.archer = Archer(main)
        self.archer.pack(fill="both", expand=True)
        ttk.Label(side, text="Reference code", style="Muted.TLabel").pack(anchor="w", pady=(5, 9))
        excerpt = ttk.Frame(side)
        excerpt.pack(fill="x")
        self.code = text_box(excerpt, height=len(SOURCE))
        ttk.Label(side, text="Live startup checks", style="Muted.TLabel").pack(anchor="w", pady=(13, 9))
        self.log = text_box(side, height=12)

    def start_animation(self, _event):
        self.panel.unbind("<Map>")
        self.animate(len(FRAMES) - 1 if self.app.preferences["reduced"] else 0)

    def animate(self, index: int) -> None:
        if not self.panel.winfo_exists() or self.app.closing:
            return
        if index == len(FRAMES):
            self.visual_done = True
            self.reveal()
            return
        _, pose, ink, duration = FRAMES[index]
        self.archer.frame(pose, ink)
        show(self.code, "\n".join(SOURCE[:index // 2 + 1]))
        if self.app.preferences["reduced"]:
            self.animate(len(FRAMES))
        else:
            self.app.after(duration, self.animate, index + 1)

    def open(self):
        self.message.configure(text="Opening local Quasar storage…")
        self._emit("Pending", "Workspace restoration")
        self.app.run("Initialize Quasar Core", lambda: initialize(self.app.core, self._emit, self.start_probe), self.ready,
                     failure=self.error, quiet=True)

    def _emit(self, stage, detail):
        self.queue.put((stage, f"{strftime('%H:%M:%S')}  {stage.upper():8}  {detail}"))

    def refresh(self):
        try:
            while True:
                stage, detail = self.queue.get_nowait()
                if stage is None:
                    self.notice = detail
                else:
                    self.records.append(detail)
        except Empty:
            pass
        self.records = self.records[-24:]
        if self.panel.winfo_exists():
            show(self.log, "\n".join(self.records))
            self.log.see("end")
        else:
            for line in self.records:
                self.app.console.append("Diagnostics", line)
            self.records.clear()
            if self.notice:
                if self.app.model_notice.cget("text") == "Checking selected model…":
                    self.app.model_notice.configure(text=self.notice)
                self.notice = None
        if self.panel.winfo_exists() or (self.probe and self.probe.is_alive()) or not self.queue.empty():
            self.app.after(75, self.refresh)

    def ready(self, startup):
        self.startup = startup
        self.message.configure(text="Quasar Core ready.")
        self.reveal()

    def reveal(self):
        if self.startup is None or self.app.closing:
            return
        if self.app.preferences["full_intro"] and not self.visual_done:
            return
        result, selected = self.startup
        self.startup = None
        self.archer.frame("draw", 100)
        self.app._started(result)
        self._emit("Ready", f"{self.app.space} workspace restored")
        if selected:
            self.app.model_notice.configure(text="Checking selected model…")

    def start_probe(self, selected):
        self.probe = Thread(target=self._probe, args=(selected,), daemon=True)
        self.probe.start()

    def _probe(self, selected):
        self.queue.put((None, check_model(selected, self._emit)))

    def error(self, message):
        self._emit("Failed", f"Required startup checks: {message}")
        self._emit("Skipped", "Workspace and model checks require local storage")
        self.message.configure(text=f"Core startup failed. {message}")
        if self.retry is None:
            self.retry = button(self.message.master, "Retry", self.open)
