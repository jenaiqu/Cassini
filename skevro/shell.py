"""Workstation chrome and compact model indicator."""
import tkinter as tk
from tkinter import ttk

from skevro.chat import core
from skevro.systems import Systems
from skevro.jobs import Jobs
from skevro.workspaces import knowledge, projects
from skevro.session import WORKSPACES
from skevro.widgets import BLACK, button, nav_icon


def header(app):
    bar = ttk.Frame(app.root, style="Chrome.TFrame", padding=(12, 5))
    bar.pack(fill="x")
    ttk.Label(bar, text=" SKEVRO", image=app.brand_mark, compound="left", style="Brand.TLabel").pack(side="left")
    app.breadcrumb = ttk.Label(bar, text="", style="Chrome.TLabel")
    app.breadcrumb.pack(side="left", padx=(16, 0))
    button(bar, "Commands  Ctrl+K", app.palette, "right")
    app.status = ttk.Label(bar, text="Local Core ready", style="Ready.Status.TLabel")
    app.status.pack(side="right", padx=(0, 10))
    ttk.Separator(app.root).pack(fill="x")


def navigation(app, parent):
    rail = ttk.Frame(parent, padding=(7, 13), style="Chrome.TFrame")
    rail.pack(side="left", fill="y")
    ttk.Separator(parent, orient="vertical").pack(side="left", fill="y")
    app.nav_icons = [nav_icon(app.root, index) for index in range(len(WORKSPACES))]
    app.nav = {}
    for icon, name in zip(app.nav_icons, WORKSPACES, strict=True):
        widget = ttk.Button(rail, text=name, image=icon, compound="left", style="Nav.TButton",
                            command=lambda target=name: app.navigate(target))
        widget.pack(fill="x", pady=(0, 3))
        app.nav[name] = widget


def footer(app):
    bar = ttk.Frame(app.root, padding=(7, 3), style="Chrome.TFrame")
    bar.pack(side="bottom", fill="x")
    button(bar, "Activity", app.toggle_console)
    button(bar, "Expand", app.maximize_console)
    app.model_notice = button(bar, "Check model status", app.model_status, "right")


def open_workspace(app, name: str) -> None:
    previous = app.frames.get(app.space)
    if previous is not None and name == app.space:
        return
    app.workspace_motion.cancel()
    focus = app.root.focus_get()
    if previous is not None:
        if focus and str(focus).startswith(f"{previous}."):
            app.workspace_focus[app.space] = focus
        previous.pack_forget()
    if name not in app.frames:
        frame = app.frames[name] = ttk.Frame(app.workspace)
        builders = dict(Core=core, Operations=Jobs, Knowledge=knowledge, Projects=projects, Systems=Systems)
        builders[name](app, frame)
    frame = app.frames[name]
    frame.pack(fill="both", expand=True)
    app.space = name
    app.breadcrumb.configure(text=f"/  {name}")
    for target, control in app.nav.items():
        control.configure(style="Active.Nav.TButton" if target == name else "Nav.TButton")
    if focused := app.workspace_focus.get(name):
        if focused.winfo_exists():
            focused.focus_set()
    if previous is not None:
        app.workspace_motion.play(170, lambda value: frame.pack_configure(pady=(round(6 * (1-value)**3), 0)))
    app.schedule_save()


def command_palette(self):
    window = tk.Toplevel(self.root, bg=BLACK)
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
    for label, target in (("Core layout", "Core"), ("Engineering layout", "Operations"),
                          ("Research layout", "Knowledge")):
        button(panel, label, lambda name=target: (self.preset(name), window.destroy()))


def callback_failed(app):
    if app.closing:
        return
    if app.ready:
        app.status.configure(text="Interface action failed", style="Error.Status.TLabel")
        app.console.append("Diagnostics", "FAILED  Desktop action. Switch workspaces or reopen SKEVRO.")
    elif hasattr(app, "boot"):
        app.boot.error("The startup interface failed. Close and reopen SKEVRO.")
