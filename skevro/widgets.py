"""SKEVRO workstation tokens and shared native widgets."""
import json
import tkinter as tk
from tkinter import font, ttk

BLACK, PANEL, RAISED = "#0C0E12", "#11151C", "#191E28"
WHITE, MUTED, LINE = "#E4E8F0", "#9AA3B4", "#252B36"
ACCENT, FOCUS, SELECT = "#C5B7FA", "#CFF2F7", "#33304A"
COPPER, AQUA, GREEN, AMBER, ROSE = "#F4AB86", "#92DDE8", "#95E0BB", "#F4CF89", "#FF9DAD"
MONO = "SkevroMono"
BODY = "SkevroBody"


def theme(root, compact: bool = False) -> None:
    root.configure(bg=BLACK)
    windowing = root.tk.call("tk", "windowingsystem")
    mono, body = ("Consolas", "Segoe UI") if windowing == "win32" else ("DejaVu Sans Mono", "DejaVu Sans")
    for name, family, size, weight in ((BODY, body, 10, "normal"), (MONO, mono, 10, "normal"),
                                       ("SkevroTitle", body, 19, "bold"), ("SkevroBrand", mono, 13, "bold")):
        root.tk.call("font", "configure" if name in font.names(root) else "create", name,
                     "-family", family, "-size", size, "-weight", weight)
    root.option_add("*Font", BODY)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=BODY, background=BLACK, foreground=WHITE, bordercolor=LINE,
                    lightcolor=LINE, darkcolor=LINE, fieldbackground=PANEL, selectbackground=SELECT)
    style.configure("TButton", background=PANEL, padding=(9, 3 if compact else 5))
    style.map("TButton", background=[("active", RAISED), ("focus", SELECT)], foreground=[("disabled", "#778295"), ("focus", FOCUS)])
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Status.TLabel", background=RAISED, foreground=ACCENT, padding=(9, 4))
    for name, color in (("Ready", GREEN), ("Warning", AMBER), ("Error", ROSE)):
        style.configure(f"{name}.Status.TLabel", foreground=color)
    workstation_styles(style, root, compact)


def workstation_styles(style, root, compact):
    style.configure("Chrome.TFrame", background=PANEL)
    style.configure("Chrome.TLabel", background=PANEL, foreground=MUTED)
    style.configure("Rail.TFrame", background=PANEL)
    style.configure("Rail.TLabel", background=PANEL, foreground=MUTED)
    style.configure("Rail.Heading.TLabel", background=PANEL, foreground=ACCENT)
    style.configure("Nav.TButton", background=PANEL, padding=(7, 6), anchor="w", borderwidth=0)
    style.configure("Active.Nav.TButton", background=SELECT, foreground=FOCUS, padding=(7, 6), anchor="w", borderwidth=0)
    style.map("Active.Nav.TButton", background=[("active", SELECT), ("focus", SELECT)])
    style.configure("Work.TPanedwindow", background=LINE, sashwidth=5)
    style.configure("Title.TLabel", font="SkevroTitle")
    style.configure("Brand.TLabel", font="SkevroBrand", foreground=COPPER, background=PANEL)
    style.configure("Treeview", rowheight=font.nametofont(BODY, root).metrics("linespace") + (6 if compact else 10))
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", WHITE)])
    style.layout("Quiet.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"unit": "1", "sticky": "nswe"})]})])
    style.configure("Quiet.Vertical.TScrollbar", background="#394358", troughcolor=BLACK, borderwidth=0,
                    arrowsize=10, lightcolor="#394358", darkcolor="#394358")
    style.map("Quiet.Vertical.TScrollbar", background=[("active", "#64748C")])
    style.configure("TNotebook.Tab", padding=(10, 5))
    style.map("TNotebook.Tab", background=[("selected", SELECT)])
    style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", WHITE)])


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
    scroll = ttk.Scrollbar(frame, command=tree.yview, style="Quiet.Vertical.TScrollbar")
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
                picture.put((COPPER, GREEN, AQUA, ACCENT, AMBER)[index], (x, y+1))
    return picture
