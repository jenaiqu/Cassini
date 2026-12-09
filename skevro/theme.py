"""Semantic palette, typography, and native Tk component styles."""
from tkinter import font, ttk

BLACK, PANEL, RAISED = "#111116", "#17171e", "#20202a"
WHITE, MUTED, LINE = "#e8e6ef", "#a9a6b7", "#2b2a35"
ACCENT, FOCUS, SELECT = "#c6a8f0", "#e3d3fa", "#332842"
COPPER, AQUA, GREEN, AMBER, ROSE = "#e7ad99", "#a8c6eb", "#9bd5b4", "#edc586", "#ee9da9"
DISABLED, THUMB, LINK, ON_ACCENT = "#777582", "#545160", "#a8c8fb", "#191022"
BODY, MONO = "SkevroBody", "SkevroMono"
META, SECTION, TITLE, BRAND = "SkevroMeta", "SkevroSection", "SkevroTitle", "SkevroBrand"
XS, SM, MD, LG, XL = 4, 8, 12, 16, 24


def theme(root, compact: bool = False) -> None:
    root.configure(bg=BLACK)
    typography(root)
    root.option_add("*Menu.font", BODY)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=BODY, background=BLACK, foreground=WHITE, bordercolor=LINE,
                    lightcolor=LINE, darkcolor=LINE, fieldbackground=PANEL, selectbackground=SELECT)
    surfaces(style)
    controls(style, compact)
    technical(style, root, compact)


def typography(root) -> None:
    windowing = root.tk.call("tk", "windowingsystem")
    if windowing == "win32":
        ui, code = "Segoe UI", "Consolas"
    elif windowing == "aqua":
        ui, code = "Helvetica Neue", "Menlo"
    else:
        families = set(font.families(root))
        ui = "DejaVu Sans" if "DejaVu Sans" in families else "Helvetica"
        code = "DejaVu Sans Mono" if "DejaVu Sans Mono" in families else "Courier"
    existing = set(font.names(root))
    for name, family, size, weight in ((BODY, ui, 10, "normal"), (MONO, code, 10, "normal"),
                                       (META, ui, 9, "normal"), (SECTION, ui, 10, "bold"),
                                       (TITLE, ui, 17, "bold"), (BRAND, ui, 11, "bold")):
        root.tk.call("font", "configure" if name in existing else "create", name,
                     "-family", family, "-size", size, "-weight", weight)


def surfaces(style) -> None:
    for surface in ("Chrome", "Rail", "Composer"):
        style.configure(f"{surface}.TFrame", background=PANEL)
        style.configure(f"{surface}.TLabel", background=PANEL, foreground=MUTED, font=META)
    style.configure("Muted.TLabel", foreground=MUTED, font=META)
    style.configure("Title.TLabel", font=TITLE)
    style.configure("Section.TLabel", font=SECTION)
    style.configure("Rail.Heading.TLabel", background=PANEL, foreground=WHITE, font=SECTION)
    style.configure("Brand.TLabel", font=BRAND, foreground=WHITE, background=PANEL)
    style.configure("Status.TLabel", background=PANEL, foreground=ACCENT, font=META, padding=(SM, XS))
    for name, color in (("Ready", GREEN), ("Warning", AMBER), ("Error", ROSE)):
        style.configure(f"{name}.Status.TLabel", foreground=color)
    style.configure("Work.TPanedwindow", background=LINE, sashwidth=4)
    style.configure("TSeparator", background=LINE)


def controls(style, compact) -> None:
    style.configure("TButton", background=RAISED, padding=(SM, XS if compact else 5), relief="flat",
                    borderwidth=0, focuscolor=FOCUS, focusthickness=1, width=0)
    style.map("TButton", background=[("disabled", PANEL), ("pressed", SELECT), ("active", SELECT)],
              foreground=[("disabled", DISABLED), ("focus", FOCUS)])
    style.configure("Quiet.TButton", background=BLACK, foreground=MUTED)
    style.configure("Chrome.TButton", background=PANEL, foreground=MUTED)
    style.configure("Primary.TButton", background=ACCENT, foreground=ON_ACCENT, font=SECTION)
    style.map("Primary.TButton", background=[("disabled", RAISED), ("active", FOCUS)], foreground=[
        ("disabled", DISABLED), ("!disabled", ON_ACCENT)])
    style.configure("Nav.TButton", background=PANEL, foreground=MUTED, padding=(SM, 6), anchor="w")
    style.configure("Active.Nav.TButton", background=SELECT, foreground=FOCUS)
    style.map("Active.Nav.TButton", background=[("active", SELECT), ("!active", SELECT)])
    style.configure("TEntry", padding=XS, borderwidth=1)
    style.configure("TCombobox", padding=(XS, 3), arrowcolor=MUTED)
    style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", WHITE)])
    style.configure("TMenubutton", background=PANEL, padding=(SM, XS), arrowcolor=MUTED)
    style.configure("TCheckbutton", background=BLACK, padding=(0, XS))
    style.map("TCheckbutton", background=[("active", BLACK)], foreground=[("active", FOCUS)])


def technical(style, root, compact) -> None:
    style.configure("Treeview", background=BLACK, borderwidth=0, fieldbackground=BLACK, padding=0,
                    rowheight=font.nametofont(BODY, root).metrics("linespace") + (6 if compact else 10))
    style.configure("Treeview.Heading", background=PANEL, font=META, relief="flat", padding=(SM, XS))
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", WHITE)])
    style.layout("Quiet.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"unit": "1", "sticky": "nswe"})]})])
    style.configure("Quiet.Vertical.TScrollbar", background=THUMB, troughcolor=BLACK, borderwidth=0,
                    arrowsize=9, lightcolor=THUMB, darkcolor=THUMB)
    style.map("Quiet.Vertical.TScrollbar", background=[("active", MUTED)])
    style.configure("TNotebook", borderwidth=0, tabmargins=0)
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(MD, 5), borderwidth=0)
    style.map("TNotebook.Tab", background=[("selected", SELECT), ("active", RAISED)],
              foreground=[("selected", FOCUS)])
