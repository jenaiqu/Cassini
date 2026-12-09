"""Interactive update checks and explicit handoff to Windows Setup."""
import sys
import webbrowser
from tkinter import messagebox, ttk

from cassini import __version__
from skevro.updates import RELEASES, PreparedUpdate, check
from skevro.widgets import button, heading, show, text_box


class UpdatePanel:
    def __init__(self, app, parent):
        self.app = app
        self.release = None
        heading(parent, f"SKEVRO {__version__}", "Updates from the official SKEVRO release channel")
        bar = ttk.Frame(parent)
        bar.pack(fill="x")
        button(bar, "Check for updates", self.check)
        self.apply = button(bar, "Download and verify", self.download)
        self.apply.state(["disabled"])
        button(bar, "Open release page", lambda: webbrowser.open(RELEASES))
        self.output = text_box(parent, height=8)
        show(self.output, "Updates keep your conversations and settings. SKEVRO asks before opening Windows Setup.")

    def check(self):
        def found(release):
            self.release = release
            if not release:
                show(self.output, "No newer installer has been published to the stable channel.")
                return
            show(self.output, f"SKEVRO {release.version} • {release.size / 1024**2:.1f} MiB\n\n{release.notes}")
            if sys.platform == "win32" and getattr(sys, "frozen", False):
                self.apply.state(["!disabled"])

        if self.app.run("Check for updates", check, found, quiet=True, failure=self.failed):
            self.release = None
            self.apply.state(["disabled"])
            show(self.output, "Checking the official release channel…")

    def download(self):
        release = self.release
        if release and self.app.run("Download update", lambda: PreparedUpdate(release), self.approve,
                                    quiet=True, failure=self.failed):
            self.apply.state(["disabled"])
            show(self.output, f"Downloading and verifying SKEVRO {release.version}…")

    def approve(self, prepared):
        if messagebox.askyesno("Install verified update",
                               f"Close SKEVRO and open Windows Setup for version {prepared.release.version}?",
                               parent=self.app.root):
            self.app.update = prepared
            self.app.close()
        else:
            prepared.cancel()
            self.apply.state(["!disabled"])
            show(self.output, "Installation cancelled.")

    def failed(self, message):
        show(self.output, message)
        if self.release:
            self.apply.state(["!disabled"])
