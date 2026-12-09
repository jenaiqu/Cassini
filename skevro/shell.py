"""Workstation chrome and compact model indicator."""
from tkinter import ttk

from skevro.session import WORKSPACES
from skevro.widgets import button, nav_icon


def header(app):
    bar = ttk.Frame(app.root, padding=(13, 8))
    bar.pack(fill="x")
    ttk.Label(bar, text=" SKEVRO", image=app.brand_mark, compound="left", style="Brand.TLabel").pack(side="left")
    ttk.Label(bar, text="Quasar Workstation", style="Muted.TLabel").pack(side="left", padx=(12, 0))
    button(bar, "Commands  Ctrl+K", app.palette, "right")
    app.status = ttk.Label(bar, text="Local Core ready", style="Status.TLabel")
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
