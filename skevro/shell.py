"""Workstation chrome and compact model indicator."""
from tkinter import ttk

from skevro.chat import core
from skevro.systems import Systems
from skevro.jobs import Jobs
from skevro.workspaces import Knowledge, Projects
from skevro.session import WORKSPACES
from skevro.icons import nav_icon
from skevro.theme import MD, SM, XS
from skevro.widgets import button


def header(app):
    bar = ttk.Frame(app.root, style="Chrome.TFrame", padding=(MD, 5))
    bar.pack(fill="x")
    ttk.Label(bar, text="  SKEVRO", image=app.brand_mark, compound="left", style="Brand.TLabel").pack(side="left")
    app.breadcrumb = ttk.Label(bar, text="", style="Chrome.TLabel")
    app.breadcrumb.pack(side="left", padx=(MD, 0))
    button(bar, "Commands  Ctrl+K", app.palette, "right", style="Chrome.TButton")
    app.model_notice = button(bar, "Model status", app.model_status, "right", style="Chrome.TButton")
    app.status = ttk.Label(bar, text="Local Core ready", style="Ready.Status.TLabel")
    app.status.pack(side="right", padx=(0, 10))
    ttk.Separator(app.root).pack(fill="x")


def navigation(app, parent):
    rail = ttk.Frame(parent, padding=(SM, MD), style="Chrome.TFrame")
    rail.pack(side="left", fill="y")
    ttk.Separator(parent, orient="vertical").pack(side="left", fill="y")
    ttk.Label(rail, text="WORKSPACE", style="Chrome.TLabel").pack(anchor="w", padx=SM, pady=(0, SM))
    app.nav_icons = [(nav_icon(app.root, index), nav_icon(app.root, index, active=True))
                     for index in range(len(WORKSPACES))]
    app.nav = {}
    for icon, name in zip(app.nav_icons, WORKSPACES, strict=True):
        widget = ttk.Button(rail, text=f" {name}", image=icon[0], compound="left", style="Nav.TButton",
                            command=lambda target=name: app.navigate(target))
        widget.pack(fill="x", pady=(0, XS))
        app.nav[name] = widget
    app.recent_host = ttk.Frame(rail, style="Chrome.TFrame")


def footer(app):
    bar = ttk.Frame(app.root, padding=(7, 3), style="Chrome.TFrame")
    bar.pack(side="bottom", fill="x")
    button(bar, "Activity", app.toggle_console)
    button(bar, "Expand", app.maximize_console)
    ttk.Label(bar, text="Local profile", style="Chrome.TLabel").pack(side="right", padx=SM)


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
        builders = dict(Core=core, Operations=Jobs, Knowledge=Knowledge, Projects=Projects, Systems=Systems)
        builders[name](app, frame)
    frame = app.frames[name]
    frame.pack(fill="both", expand=True)
    app.space = name
    app.breadcrumb.configure(text=f"/  {name}")
    if name == "Core":
        app.recent_host.pack(fill="x", pady=(MD, 0))
    else:
        app.recent_host.pack_forget()
    for index, (target, control) in enumerate(app.nav.items()):
        active = target == name
        control.configure(style="Active.Nav.TButton" if active else "Nav.TButton", image=app.nav_icons[index][active])
    if focused := app.workspace_focus.get(name):
        if focused.winfo_exists():
            focused.focus_set()
    if previous is not None:
        app.workspace_motion.play(170, lambda value: frame.pack_configure(pady=(round(6 * (1-value)**3), 0)))
    app.schedule_save()


def callback_failed(app):
    if app.closing:
        return
    if app.ready:
        app.status.configure(text="Interface action failed", style="Error.Status.TLabel")
        app.console.append("Diagnostics", "FAILED  Desktop action. Switch workspaces or reopen SKEVRO.")
    elif hasattr(app, "boot"):
        app.boot.error("The startup interface failed. Close and reopen SKEVRO.")
