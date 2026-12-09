"""Search and invoke the same commands already available on the desktop."""
import tkinter as tk
from tkinter import ttk

from skevro.session import WORKSPACES
from skevro.theme import BLACK, WHITE, SELECT, BODY, MD, SM
from skevro.widgets import button


def command_palette(app):
    window = tk.Toplevel(app.root, bg=BLACK)
    window.title("SKEVRO commands")
    window.transient(app.root)
    window.geometry("430x320")
    panel = ttk.Frame(window, padding=MD)
    panel.pack(fill="both", expand=True)
    search = tk.StringVar()
    ttk.Label(panel, text="Find a command", style="Section.TLabel").pack(anchor="w")
    entry = ttk.Entry(panel, textvariable=search)
    entry.pack(fill="x", pady=SM)
    results = tk.Listbox(panel, bg=BLACK, fg=WHITE, selectbackground=SELECT, font=BODY,
                         highlightthickness=0, relief="flat", activestyle="none", exportselection=False)
    results.pack(fill="both", expand=True)
    actions = [(f"Open {name}", lambda key=name: app.navigate(key)) for name in WORKSPACES]
    actions.extend((("Toggle activity console", app.toggle_console), ("Model status", app.model_status),
                    ("Expand activity console", app.maximize_console)))
    actions.extend((f"{label} layout", lambda key=key: app.preset(key)) for label, key in
                   (("Core", "Core"), ("Engineering", "Operations"), ("Research", "Knowledge")))
    chosen = []

    def activate(_=None):
        if selected := results.curselection():
            callback = chosen[selected[0]][1]
            window.destroy()
            callback()

    window.bind("<Escape>", lambda _: window.destroy())
    window.bind("<Return>", activate)
    results.bind("<Double-Button-1>", activate)
    button(panel, "Run command", activate, style="Primary.TButton")
    search.trace_add("write", lambda *_: refill(results, actions, chosen, search.get()))
    refill(results, actions, chosen, "")
    entry.bind("<Down>", lambda _: results.focus_set())
    entry.focus_set()


def refill(results, commands, chosen, query):
    terms = query.casefold().split()
    chosen[:] = [(label, action) for label, action in commands if all(word in label.casefold() for word in terms)]
    results.delete(0, "end")
    for label, _ in chosen:
        results.insert("end", label)
    if chosen:
        results.selection_set(0)
