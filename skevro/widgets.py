"""SKEVRO workstation tokens and shared native widgets."""
import json
import tkinter as tk
from tkinter import ttk

from skevro.theme import BLACK, BODY, FOCUS, LINE, MONO, SELECT, WHITE
from skevro.theme import ACCENT as ACCENT, AMBER as AMBER, AQUA as AQUA, COPPER as COPPER
from skevro.theme import GREEN as GREEN, MUTED as MUTED, RAISED as RAISED, ROSE as ROSE, theme as theme


def text_box(parent, *, height=8, technical=True, framed=True, scroll_observer=None) -> tk.Text:
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    widget = tk.Text(frame, bg=BLACK, fg=WHITE, insertbackground=WHITE, selectbackground=SELECT,
                     relief="flat", highlightthickness=int(framed), highlightbackground=LINE, font=MONO if technical else BODY,
                     height=height, wrap="word", padx=12, pady=10, undo=False)
    def scroll_view(*args):
        widget.yview(*args)
        if scroll_observer:
            scroll_observer(widget)

    scroll = ttk.Scrollbar(frame, command=scroll_view, style="Quiet.Vertical.TScrollbar")
    widget.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    widget.pack(side="left", fill="both", expand=True)
    widget.configure(state="disabled", takefocus=True, highlightcolor=FOCUS)
    widget.bind("<Control-a>", lambda _: select_all(widget))
    widget.bind("<Control-A>", lambda _: select_all(widget))
    if scroll_observer:
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Prior>", "<Next>",
                         "<Control-Home>", "<Control-End>", "<B1-Motion>"):
            widget.bind(sequence, lambda _: scroll_observer(widget), add="+")
    return widget


def select_all(widget):
    widget.tag_add("sel", "1.0", "end-1c")
    return "break"


def append_text(widget, text: str, *, limit: int) -> None:
    """Add output without resetting a reader's selection or viewport."""
    at_end = widget.yview()[1] >= .999 and not widget.tag_ranges("sel")
    anchor = widget.index("@0,0")
    widget.mark_set("skevro_view", anchor)
    widget.configure(state="normal")
    widget.insert("end", text)
    length = widget.count("1.0", "end-1c", "chars")
    if length and length[0] > limit:
        widget.delete("1.0", f"1.0+{length[0]-limit}c")
    widget.configure(state="disabled")
    widget.see("end") if at_end else widget.yview("skevro_view")
    widget.mark_unset("skevro_view")


def show(widget, value) -> None:
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("end", value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2))
    widget.configure(state="disabled")


def heading(parent, title, detail) -> None:
    ttk.Label(parent, text=title, style="Title.TLabel").pack(anchor="w")
    ttk.Label(parent, text=detail, style="Muted.TLabel", wraplength=760).pack(anchor="w", pady=(0, 14))


def field(parent, label, width=19) -> ttk.Entry:
    ttk.Label(parent, text=label).pack(side="left", padx=(0, 4))
    entry = ttk.Entry(parent, width=width)
    entry.pack(side="left", padx=(0, 10), fill="x")
    return entry


def button(parent, title, command, side="left", *, style="TButton") -> ttk.Button:
    widget = ttk.Button(parent, text=title, command=command, style=style)
    widget.pack(side=side, padx=(0, 5))
    return widget


def table(parent, columns) -> ttk.Treeview:
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=[col[0] for col in columns], show="headings", height=7)
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=60)
    scroll = ttk.Scrollbar(frame, command=tree.yview, style="Quiet.Vertical.TScrollbar")
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return tree


def rows(tree, items) -> None:
    tree.delete(*tree.get_children())
    for key, values in items:
        tree.insert("", "end", iid=key, values=values)
