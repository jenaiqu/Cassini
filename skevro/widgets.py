"""Monochrome native widgets shared by desktop workspaces."""
import json
import tkinter as tk
from tkinter import font, ttk

BLACK, PANEL, WHITE, MUTED, LINE = "#000000", "#111111", "#f5f5f5", "#ababab", "#303030"
MONO = "SkevroMono"
BODY = "SkevroBody"


def theme(root, compact: bool = False) -> None:
    root.configure(bg=BLACK)
    windowing = root.tk.call("tk", "windowingsystem")
    mono, body = ("Consolas", "Segoe UI") if windowing == "win32" else ("Courier", "Helvetica")
    for name, family, size, weight in ((BODY, body, 10, "normal"), (MONO, mono, 10, "normal"),
                                       ("SkevroTitle", body, 24, "bold"), ("SkevroBrand", mono, 15, "bold")):
        root.tk.call("font", "configure" if name in font.names(root) else "create", name,
                     "-family", family, "-size", size, "-weight", weight)
    root.option_add("*Font", BODY)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=BODY, background=BLACK, foreground=WHITE, bordercolor=LINE,
                    lightcolor=LINE, darkcolor=LINE, fieldbackground=PANEL, selectbackground="#353535")
    style.configure("TButton", background=PANEL, padding=(10, 4 if compact else 8))
    style.map("TButton", background=[("active", "#353535"), ("focus", "#303030")], foreground=[("disabled", "#666666")])
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Title.TLabel", font="SkevroTitle")
    style.configure("Brand.TLabel", font="SkevroBrand")
    style.configure("Treeview", rowheight=22 if compact else 29)
    style.map("Treeview", background=[("selected", "#383838")], foreground=[("selected", WHITE)])
    style.configure("Vertical.TScrollbar", background="#292929", troughcolor=BLACK, arrowcolor=WHITE)
    style.configure("TNotebook.Tab", padding=(13, 5))
    style.map("TNotebook.Tab", background=[("selected", "#262626")])
    style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", WHITE)])


def text_box(parent, *, height=8) -> tk.Text:
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    widget = tk.Text(frame, bg=BLACK, fg=WHITE, insertbackground=WHITE, selectbackground="#393939",
                     relief="flat", highlightthickness=1, highlightbackground=LINE, font=MONO,
                     height=height, wrap="word", padx=12, pady=10, undo=False)
    scroll = ttk.Scrollbar(frame, command=widget.yview)
    widget.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    widget.pack(side="left", fill="both", expand=True)
    widget.configure(state="disabled", takefocus=True, highlightcolor=MUTED)
    widget.bind("<Control-a>", lambda _: select_all(widget))
    widget.bind("<Control-A>", lambda _: select_all(widget))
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


def button(parent, title, command, side="left") -> ttk.Button:
    widget = ttk.Button(parent, text=title, command=command)
    widget.pack(side=side, padx=(0, 5))
    return widget


def table(parent, columns) -> ttk.Treeview:
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=[col[0] for col in columns], show="headings", height=7)
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=60)
    scroll = ttk.Scrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return tree


def rows(tree, items) -> None:
    tree.delete(*tree.get_children())
    for key, values in items:
        tree.insert("", "end", iid=key, values=values)


def nav_icon(root, index):
    glyphs = (
        (0x18, 0x24, 0x42, 0x99, 0x99, 0x42, 0x24, 0x18),
        (0xff, 0x81, 0xa5, 0x81, 0xbd, 0x81, 0xa5, 0xff),
        (0x18, 0x24, 0x5a, 0xa5, 0x81, 0x5a, 0x24, 0x18),
        (0x70, 0x88, 0xff, 0x81, 0x81, 0x81, 0x81, 0xff),
        (0x3c, 0x42, 0xa5, 0x81, 0x81, 0xa5, 0x42, 0x3c),
    )
    picture = tk.PhotoImage(master=root, width=14, height=10)
    for y, bits in enumerate(glyphs[index]):
        for x in range(8):
            if bits & (0x80 >> x):
                picture.put(WHITE, (x, y+1))
    return picture
