"""Short native boot animation that follows real Core completion."""
from tkinter import ttk

from skevro.widgets import button

STARTUP = ("        /\\", "       /  \\", "      / /\\ \\", "     /_/  \\_\\", "     \\ \\  / /", "      \\_\\/_/")


class Boot:
    def __init__(self, app):
        self.app = app
        self.skipped = False
        self.assembled = False
        self.result = None
        self.panel = ttk.Frame(app.root, padding=32)
        self.panel.pack(fill="both", expand=True)
        ttk.Label(self.panel, text="SKEVRO", style="Title.TLabel").pack(anchor="center", pady=(45, 6))
        self.symbol = ttk.Label(self.panel, text="", style="Brand.TLabel", justify="left")
        self.symbol.pack(pady=14)
        self.message = ttk.Label(self.panel, text="Opening local Quasar storage…", wraplength=580)
        self.message.pack(pady=12)
        button(self.panel, "Skip animation", self.skip, "top")
        self.retry = None
        app.after(0, self.animate)
        self.open()

    def open(self):
        self.message.configure(text="Opening local Quasar storage…")
        self.app.run("Initialize Quasar Core", self.app.core.diagnostics, self.ready,
                     failure=self.error, quiet=True)

    def animate(self, index=1):
        if not self.panel.winfo_exists():
            return
        complete = self.app.preferences["reduced"] or self.skipped or index >= len(STARTUP)
        self.symbol.configure(text="\n".join(STARTUP if complete else STARTUP[:index]))
        if complete:
            self.assembled = True
            self.reveal()
        else:
            self.app.after(30, self.animate, index + 1)

    def ready(self, result):
        self.result = result
        self.message.configure(text="Quasar Core opened local SQLite storage.")
        self.reveal()

    def reveal(self):
        if self.assembled and self.result is not None and self.panel.winfo_exists():
            self.app._started(self.result)

    def skip(self):
        self.skipped = True
        self.animate()

    def error(self, message):
        self.message.configure(text=f"Core startup failed. {message}")
        if self.retry is None:
            self.retry = button(self.panel, "Retry", self.open, "top")
