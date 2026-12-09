"""Compact presentation of scoped records rather than raw serialized documents."""
from tkinter import ttk

from skevro.theme import MD
from skevro.widgets import show, text_box


class RecordInspector:
    def __init__(self, parent, sections):
        self.tabs = ttk.Notebook(parent)
        self.tabs.pack(fill="both", expand=True)
        self.views = {}
        for section in sections:
            panel = ttk.Frame(self.tabs, padding=(0, 6))
            self.tabs.add(panel, text=section)
            self.views[section] = text_box(panel, height=5, technical=False, framed=False)

    def display(self, **contents):
        for label, widget in self.views.items():
            show(widget, contents.get(label, ""))


def split_regions(parent):
    pane = ttk.Panedwindow(parent, orient="horizontal", style="Work.TPanedwindow")
    pane.pack(fill="both", expand=True, pady=(8, 0))
    primary, detail = ttk.Frame(pane), ttk.Frame(pane, padding=(MD, 0, 0, 0))
    pane.add(primary, weight=5)
    pane.add(detail, weight=4)
    return primary, detail


def sequence(rows, format_row, empty):
    return "\n\n".join(format_row(row) for row in rows) if rows else empty
