"""Search the local list of conversations by ID or project."""
import tkinter as tk
from tkinter import ttk

from skevro.widgets import BLACK, button, rows, table


def matches(items: list[dict], query: str) -> list[dict]:
    terms = query.casefold().split()
    return [item for item in items if all(term in f"{item['id']} {item.get('project') or ''}".casefold()
                                        for term in terms)]


def browse(app, items: list[dict], select) -> None:
    panel = tk.Toplevel(app.root, bg=BLACK)
    panel.title("Conversation history")
    panel.geometry("530x365")
    panel.transient(app.root)
    panel.bind("<Escape>", lambda _: panel.destroy())
    area = ttk.Frame(panel, padding=13)
    area.pack(fill="both", expand=True)
    query = tk.StringVar()
    ttk.Label(area, text="Find by project or conversation ID").pack(anchor="w")
    entry = ttk.Entry(area, textvariable=query)
    entry.pack(fill="x", pady=(5, 9))
    results = table(area, [("project", "Project", 145), ("id", "Conversation", 330)])

    def show(*_):
        rows(results, [(item["id"], (item.get("project") or "Personal", item["id"]))
                       for item in matches(items, query.get())])
        if keys := results.get_children():
            results.selection_set(keys[0])

    def open_selected(_=None):
        if selected := results.selection():
            select(selected[0])
            panel.destroy()

    button(area, "Open conversation", open_selected)
    panel.bind("<Return>", open_selected)
    results.bind("<Double-Button-1>", open_selected)
    query.trace_add("write", show)
    show()
    entry.focus_set()


def recent(host, items, current, open_history):
    for child in host.winfo_children():
        child.destroy()
    if not items:
        return
    ttk.Separator(host).pack(fill="x", pady=(0, 8))
    ttk.Label(host, text="RECENT CHATS", style="Chrome.TLabel").pack(anchor="w", padx=(8, 0), pady=(0, 4))
    for item in items[:5]:
        key = item["id"]
        scope = item.get("project")
        label = f"{scope[:11]} / {key[:4]}" if scope else f"Chat {key[:7]}"
        style = "Active.Nav.TButton" if key == current else "Nav.TButton"
        ttk.Button(host, text=label, command=lambda value=key: open_history(value), style=style).pack(fill="x", pady=1)
