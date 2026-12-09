"""A persistent native split that can dock the console beside or below the workspace."""
from tkinter import ttk

from skevro.motion import Motion


class Dock:
    def __init__(self, root, app, preferences):
        self.app = app
        self.preferences = preferences
        self.location = preferences["dock"]
        self.visible = preferences["console"]
        self.maximized = False
        self.motion = Motion(app.after, lambda: preferences["reduced"])
        self.panes = {name: ttk.Panedwindow(root, orient=orientation, style="Work.TPanedwindow")
                      for name, orientation in (("bottom", "vertical"), ("right", "horizontal"))}
        self.body = ttk.Frame(root)
        self.console = ttk.Frame(root, padding=(10, 3))
        self.pane = self.panes[self.location]
        self._attach()

    def _attach(self):
        self.pane.pack(fill="both", expand=True)
        self.pane.add(self.body, weight=4)
        if self.visible:
            self.pane.add(self.console, weight=1)
            self.app.after(18, self.restore)

    def restore(self):
        if not self.visible:
            return
        if self.maximized:
            self.pane.sashpos(0, 105 if self.location == "bottom" else 165)
            return
        span = self.pane.winfo_height() if self.location == "bottom" else self.pane.winfo_width()
        preferred = self.preferences["split" if self.location == "bottom" else "right_split"]
        minimum = 145 if self.location == "bottom" else 250
        self.pane.sashpos(0, min(preferred, max(220, span - minimum)))

    def remember(self):
        if self.visible and not self.maximized and self.pane.sashpos(0) >= 220:
            key = "split" if self.location == "bottom" else "right_split"
            self.preferences[key] = self.pane.sashpos(0)

    def move(self):
        self.motion.cancel()
        self.remember()
        if self.visible:
            self.pane.forget(self.console)
        self.pane.forget(self.body)
        self.pane.pack_forget()
        self.location = "right" if self.location == "bottom" else "bottom"
        self.preferences["dock"] = self.location
        self.pane = self.panes[self.location]
        self.maximized = False
        self._attach()

    def toggle(self):
        self.motion.cancel()
        self.remember()
        self._toggle_now()
        if self.visible and self.location == "bottom" and not self.app.preferences["reduced"]:
            self.app.after(25, self._animate_open, self.pane)

    def _animate_open(self, pane):
        if self.pane is pane and self.visible and not self.maximized:
            self.restore()
            end = pane.sashpos(0)
            start = pane.winfo_height()
            self.motion.play(160, lambda progress: pane.sashpos(0, round(end+(start-end)*(1-progress)**3)))

    def _toggle_now(self):
        self.motion.cancel()
        if self.visible:
            self.pane.forget(self.console)
        else:
            self.pane.add(self.console, weight=1)
            self.app.after(18, self.restore)
        self.visible = not self.visible

    def maximize(self):
        if not self.visible:
            self.toggle()
        self.remember()
        self.maximized = not self.maximized
        start = self.pane.sashpos(0)
        self.restore()
        target = self.pane.sashpos(0)
        self.pane.sashpos(0, start)
        self.motion.play(180, lambda fraction: self.pane.sashpos(
            0, round(start + (target-start) * (1 - (1-fraction)**3))))
