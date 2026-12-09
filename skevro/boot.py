"""Startup display driven by queued Core checks and a short visual transition."""
from queue import Empty, SimpleQueue
from threading import Thread
from time import strftime
from tkinter import ttk

from skevro.motion import Motion
from skevro.startup import check_model, initialize
from skevro.widgets import button, show, text_box

SOURCE = ("backend.diagnostics()", "PRAGMA quick_check(1)", "active(state(backend.data))",
          "configured_provider(provider, None)")


class Boot:
    def __init__(self, app):
        self.app = app
        self.queue = SimpleQueue()
        self.records = []
        self.probe = None
        self.notice = None
        self.source_count = 0
        self.panel = ttk.Frame(app.root, padding=28)
        self.panel.pack(fill="both", expand=True)
        main, side = ttk.Frame(self.panel, padding=10), ttk.Frame(self.panel, padding=10)
        main.pack(side="left", fill="both", expand=True)
        side.pack(side="right", fill="both", expand=True)
        ttk.Label(main, text="SKEVRO", style="Title.TLabel").pack(anchor="w", pady=(28, 6))
        self.message = ttk.Label(main, text="Opening local Quasar storage…", wraplength=360)
        self.message.pack(anchor="w", pady=(0, 9))
        button(main, "Skip animation", self.skip)
        self.retry = None
        self.log = text_box(side, height=12)
        self.motion = Motion(app.after, lambda: app.preferences["reduced"])
        self.motion.play(180, self.frame)
        self.open()
        self.app.after(45, self.refresh)

    def frame(self, fraction):
        self.source_count = max(1, round(fraction * len(SOURCE)))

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
            lines = ("REFERENCE / startup excerpts", *SOURCE[:self.source_count], "",
                     "LIVE / startup checks", *self.records)
            show(self.log, "\n".join(lines))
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
        result, selected = startup
        self.motion.cancel()
        self.app._started(result)
        self._emit("Ready", f"{self.app.space} workspace restored")
        if selected:
            self.app.model_notice.configure(text="Checking selected model…")

    def start_probe(self, selected):
        self.probe = Thread(target=self._probe, args=(selected,), daemon=True)
        self.probe.start()

    def _probe(self, selected):
        self.queue.put((None, check_model(selected, self._emit)))

    def skip(self):
        self.motion.cancel()
        self.frame(1)

    def error(self, message):
        self._emit("Failed", f"Required startup checks: {message}")
        self._emit("Skipped", "Workspace and model checks require local storage")
        self.message.configure(text=f"Core startup failed. {message}")
        if self.retry is None:
            self.retry = button(self.message.master, "Retry", self.open)
