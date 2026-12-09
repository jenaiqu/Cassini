"""Exact source display and opt-in syntax styling for code blocks."""
import io
import re
import tkinter as tk
import tokenize
from keyword import iskeyword
from tkinter import ttk

from skevro.theme import ACCENT, AQUA, BLACK, GREEN, MD, MONO, MUTED, PANEL, RAISED, WHITE
from skevro.widgets import button

LANGUAGE = re.compile(r"[A-Za-z0-9_+.#-]{1,24}")


def language(value: str) -> str:
    word = value.strip().split(maxsplit=1)
    return word[0].lower() if word and LANGUAGE.fullmatch(word[0]) else ""


def spans(source: str, syntax: str):
    if syntax not in ("python", "py") or len(source) > 16000:
        return
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            kind = {tokenize.STRING: "string", tokenize.NUMBER: "number",
                    tokenize.COMMENT: "comment"}.get(token.type)
            if token.type == tokenize.NAME and iskeyword(token.string):
                kind = "keyword"
            if kind:
                yield kind, token.start, token.end
    except (IndentationError, SyntaxError, tokenize.TokenError):
        return


def code_window(owner, source, syntax, copy) -> None:
    window = tk.Toplevel(owner, bg=BLACK)
    window.title(f"SKEVRO · {syntax or 'Code'}")
    window.transient(owner)
    window.geometry("760x450")
    window.bind("<Escape>", lambda _: window.destroy())
    frame = ttk.Frame(window, padding=MD)
    frame.pack(fill="both", expand=True)
    bar = ttk.Frame(frame, padding=(0, 0, 0, 8))
    bar.pack(fill="x")
    ttk.Label(bar, text=syntax or "Code", style="Section.TLabel").pack(side="left")
    button(bar, "Copy code", copy, "right", style="Primary.TButton")
    view = tk.Text(frame, wrap="none", font=MONO, bg=PANEL, fg=WHITE, relief="flat", padx=12, pady=8,
                   selectbackground=RAISED, highlightthickness=0)
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=view.xview)
    vertical = ttk.Scrollbar(frame, command=view.yview, style="Quiet.Vertical.TScrollbar")
    horizontal.pack(side="bottom", fill="x")
    vertical.pack(side="right", fill="y")
    view.pack(fill="both", expand=True)
    view.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
    view.insert("1.0", source)
    highlight(view, "1.0", source, syntax)
    view.configure(state="disabled")
    view.focus_set()


def highlight(view, origin: str, source: str, syntax: str) -> None:
    for name, color in (("keyword", ACCENT), ("string", GREEN), ("number", AQUA), ("comment", MUTED)):
        view.tag_configure(name, foreground=color)
    for tag, (row, col), (last_row, last_col) in spans(source, syntax):
        view.tag_add(tag, f"{origin}+{row-1}lines+{col}chars", f"{origin}+{last_row-1}lines+{last_col}chars")
