"""Quick prompt entry with an inline multiline editor for longer messages."""
import tkinter as tk
from tkinter import ttk

from skevro.theme import BODY, FOCUS, MUTED, PANEL, SELECT, WHITE
from skevro.widgets import button


class Editor:
    def __init__(self, parent, submit):
        self.container = ttk.Frame(parent, padding=(8, 6), style="Composer.TFrame")
        self.container.pack(fill="x", pady=(6, 0))
        self.frame = ttk.Frame(self.container, style="Composer.TFrame")
        self.frame.pack(fill="x")
        self.quick = ttk.Entry(self.frame)
        self.quick.pack(fill="x")
        self.large = tk.Text(self.frame, height=4, wrap="word", undo=True, bg=PANEL, fg=WHITE,
                             insertbackground=WHITE, selectbackground=SELECT, font=BODY, relief="flat",
                             padx=6, pady=5, highlightthickness=1, highlightcolor=FOCUS, highlightbackground=MUTED)
        self.tools = ttk.Frame(self.container, style="Composer.TFrame", padding=(0, 5, 0, 0))
        self.tools.pack(fill="x")
        self.mode = button(self.tools, "Multiline", self.toggle, style="Chrome.TButton")
        self.hint = ttk.Label(self.tools, text="Enter to send", style="Composer.TLabel")
        self.hint.pack(side="left", padx=(3, 0))
        self.expanded = False
        self.quick.bind("<Return>", lambda _: submit() or "break")
        self.quick.bind("<Shift-Return>", self.expand)
        self.quick.bind("<<Paste>>", self.paste)
        self.large.bind("<Control-Return>", lambda _: submit() or "break")
        self.large.bind("<Escape>", lambda _: self.collapse())
        if self.container.tk.call("tk", "windowingsystem") == "aqua":
            self.large.bind("<Command-Return>", lambda _: submit() or "break")

    def read(self) -> str:
        return self.large.get("1.0", "end-1c") if self.expanded else self.quick.get()

    def set(self, value: str) -> None:
        if "\n" in value or "\r" in value:
            self.expand()
        if self.expanded:
            self.large.delete("1.0", "end")
            self.large.insert("1.0", value)
        else:
            self.quick.delete(0, "end")
            self.quick.insert(0, value)

    def focus(self):
        (self.large if self.expanded else self.quick).focus_set()

    def expand(self, _=None):
        if not self.expanded:
            value = self.quick.get()
            self.expanded = True
            self.quick.pack_forget()
            self.large.pack(fill="x")
            self.set(value)
            self.large.mark_set("insert", "end-1c")
            self.mode.configure(text="Single line")
            self.hint.configure(text="Ctrl+Enter to send")
            self.focus()
        return "break"

    def collapse(self):
        value = self.read()
        if "\n" in value or "\r" in value:
            self.hint.configure(text="Ctrl+Enter to send multiline text")
            return "break"
        if self.expanded:
            self.expanded = False
            self.large.pack_forget()
            self.quick.pack(fill="x")
            self.set(value)
            self.mode.configure(text="Multiline")
            self.hint.configure(text="Enter to send")
            self.focus()
        return "break"

    def toggle(self):
        return self.collapse() if self.expanded else self.expand()

    def paste(self, _event):
        try:
            value = self.quick.clipboard_get()
        except tk.TclError:
            return None
        if "\n" in value or "\r" in value:
            cursor = self.quick.index("insert")
            start, end = ((self.quick.index("sel.first"), self.quick.index("sel.last"))
                          if self.quick.selection_present() else (cursor, cursor))
            current = self.quick.get()
            self.set(current[:start] + value + current[end:])
            self.large.mark_set("insert", f"1.0+{start+len(value)}c")
            return "break"
        return None
