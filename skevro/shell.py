"""Workstation chrome and compact model indicator."""
from tkinter import ttk

from skevro.chat import core
from skevro.systems import Systems
from skevro.jobs import Jobs
from skevro.workspaces import knowledge, projects
from skevro.session import WORKSPACES
from skevro.widgets import button, nav_icon


def header(app):
    bar = ttk.Frame(app.root, padding=(13, 8))
    bar.pack(fill="x")
    ttk.Label(bar, text=" SKEVRO", image=app.brand_mark, compound="left", style="Brand.TLabel").pack(side="left")
    ttk.Label(bar, text="Quasar Workstation", style="Muted.TLabel").pack(side="left", padx=(12, 0))
    button(bar, "Commands  Ctrl+K", app.palette, "right")
    app.status = ttk.Label(bar, text="Local Core ready", style="Ready.Status.TLabel")
    app.status.pack(side="right", padx=(0, 12))
    ttk.Separator(app.root).pack(fill="x")


def navigation(app, parent):
    nav = ttk.Frame(parent, padding=(8, 5))
    nav.pack(fill="x")
    app.nav_icons = [nav_icon(app.root, index) for index in range(len(WORKSPACES))]
    app.nav = {}
    for icon, name in zip(app.nav_icons, WORKSPACES, strict=True):
        widget = ttk.Button(nav, text=name, image=icon, compound="left", style="Nav.TButton",
                            command=lambda target=name: app.navigate(target))
        widget.pack(side="left", padx=(0, 2))
        app.nav[name] = widget
    button(nav, "Console", app.toggle_console, "right")


def footer(app):
    frame = ttk.Frame(app.root, padding=(11, 3))
    frame.pack(side="bottom", fill="x")
    ttk.Label(frame, text="Layouts", style="Muted.TLabel").pack(side="left", padx=(0, 10))
    for label, target in (("Core", "Core"), ("Engineering", "Operations"), ("Research", "Knowledge")):
        button(frame, label, lambda name=target: app.preset(name))
    app.model_notice = button(frame, "Check model status", app.model_status, "right")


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
    for target, control in app.nav.items():
        control.configure(style="Active.Nav.TButton" if target == name else "Nav.TButton")
    if focused := app.workspace_focus.get(name):
        if focused.winfo_exists():
            focused.focus_set()
    if previous is not None:
        app.workspace_motion.play(170, lambda value: frame.pack_configure(pady=(round(6 * (1-value)**3), 0)))
    app.schedule_save()
