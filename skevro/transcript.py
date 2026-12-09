"""Conversation display with whole-message retention and exact clipboard copy."""
import re
import tkinter as tk
from collections import deque

from skevro.motion import Motion
from skevro.widgets import ACCENT, AQUA, COPPER, MONO, MUTED, RAISED, text_box

PAGE_CHARS = 600_000
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})([^\r\n]*)\r?\n", re.MULTILINE)
INLINE = re.compile(r"(`[^`\n]+`|^#{1,6} [^\n]+|^ *(?:[-+*]|\d+[.)]) +|\$\$[^$]+\$\$|\$[^$\n]+\$)", re.MULTILINE)


def blocks(text: str):
    """Yield plain text or fenced code. Unclosed fences remain copyable."""
    pos = 0
    while match := FENCE.search(text, pos):
        start = match.end()
        marker = match[1]
        closing = re.compile(r"^ {0,3}" + re.escape(marker[0]) + "{" + str(len(marker))
                             + r",}[ \t]*\r?(?:\n|$)", re.MULTILINE).search(text, start)
        yield "body", text[pos:match.start()]
        yield "code", text[start:closing.start() if closing else len(text)]
        if not closing:
            return
        pos = closing.end()
    yield "body", text[pos:]


class Transcript:
    def __init__(self, parent):
        self.view = text_box(parent, technical=False, framed=False)
        self.messages = deque()
        self.content = {}
        self.total = 0
        self.serial = 0
        self.placeholder = True
        self.animation = None
        self.copy_menu = tk.Menu(self.view, tearoff=False)
        self.view.tag_configure("speaker", spacing1=11, spacing3=5, font=MONO)
        self.view.tag_configure("code", background=RAISED, lmargin1=10, lmargin2=10, font=MONO)
        self.view.tag_configure("heading", foreground=ACCENT, spacing1=4)
        self.view.tag_configure("inline", background=RAISED, font=MONO)
        self.view.tag_configure("math", foreground=AQUA)
        self.view.tag_configure("bullet", foreground=COPPER)
        self.view.tag_configure("notice", foreground=MUTED)
        self.view.bind("<Button-3>", self.menu)
        self.view.bind("<Shift-F10>", self.menu)

    def reset(self, rows=()):
        self.view.configure(state="normal")
        self.view.delete("1.0", "end")
        for tag, _, keys in self.messages:
            self.view.mark_unset(tag)
            self.view.tag_delete(*keys)
        self.messages.clear()
        self.content.clear()
        self.total = 0
        self.placeholder = True
        for turn in rows:
            self._insert("You", turn["request"])
            self._insert("Quasar", turn["reply"] if turn["reply"] is not None else f"[{turn['status']}]")
            self._trim()
        self.latest()
        self.view.configure(state="disabled")

    def empty(self, text):
        self.reset()
        self.view.configure(state="normal")
        self.view.insert("end", text, "notice")
        self.view.configure(state="disabled")

    def add(self, speaker, text):
        view = self.view
        at_end = view.yview()[1] >= .999 and not view.tag_ranges("sel")
        view.mark_set("reading", view.index("@0,0"))
        view.configure(state="normal")
        self._insert(speaker, text)
        self._trim()
        view.configure(state="disabled")
        self.latest() if at_end else view.yview("reading")
        view.mark_unset("reading")

    def _insert(self, speaker: str, text: str) -> None:
        view = self.view
        if self.placeholder:
            view.delete("1.0", "end")
            self.placeholder = False
        self.serial += 1
        tag = f"message-{self.serial}"
        view.mark_set(tag, "end-1c")
        view.mark_gravity(tag, "left")
        marker = f"{tag}-speaker"
        keys = [tag, marker]
        self.content[tag] = text
        view.tag_configure(marker, foreground=AQUA if speaker == "You" else COPPER)
        view.insert("end", speaker.upper() + "\n", ("speaker", tag, marker))
        for index, (kind, value) in enumerate(blocks(text)):
            if kind == "code":
                code_tag = f"code-{self.serial}-{index}"
                self.content[code_tag] = value
                keys.append(code_tag)
                view.insert("end", value, ("code", tag, code_tag))
            else:
                self._body(value, tag)
        view.insert("end", "\n\n", tag)
        self.messages.append((tag, len(text), keys))
        self.total += len(text)

    def _body(self, value, tag):
        pos = 0
        for match in INLINE.finditer(value):
            self.view.insert("end", value[pos:match.start()], tag)
            style = {"#": "heading", "`": "inline", "$": "math"}.get(match[0][0], "bullet")
            self.view.insert("end", match[0], (style, tag))
            pos = match.end()
        self.view.insert("end", value[pos:], tag)

    def _trim(self):
        # A single large message stays whole. Only old complete messages leave the view.
        while self.total > PAGE_CHARS and len(self.messages) > 2:
            start, size, keys = self.messages.popleft()
            following = self.messages[0][0]
            self.view.delete(start, following)
            self.view.mark_unset(start)
            for key in keys:
                self.view.tag_delete(key)
                self.content.pop(key, None)
            self.total -= size

    def emphasize(self, app):
        if self.animation is None:
            self.animation = Motion(app.after, lambda: app.preferences["reduced"])
        marker = f"message-{self.serial}-speaker"

        def entrance(progress):
            if marker in self.view.tag_names():
                self.view.tag_configure(marker, foreground="#FFE0C9" if progress < .6 else COPPER)

        self.animation.play(135, entrance)

    def latest(self):
        self.view.see("end")

    def copy(self, key):
        root = self.view.winfo_toplevel()
        root.clipboard_clear()
        root.clipboard_append(self.content[key])

    def menu(self, event):
        view = self.view
        keyboard = event.type == tk.EventType.KeyPress
        at = view.index("sel.first" if view.tag_ranges("sel") else "insert") if keyboard else f"@{event.x},{event.y}"
        tags = view.tag_names(at)
        menu = self.copy_menu
        menu.delete(0, "end")
        for prefix, label in (("message-", "Copy complete message"), ("code-", "Copy code block")):
            key = next((tag for tag in tags if tag.startswith(prefix) and tag in self.content), None)
            if key is not None:
                menu.add_command(label=label, command=lambda value=key: self.copy(value))
        if view.tag_ranges("sel"):
            menu.add_command(label="Copy selection", command=lambda: view.event_generate("<<Copy>>"))
        if menu.index("end") is not None:
            x, y = (view.winfo_rootx()+20, view.winfo_rooty()+20) if keyboard else (event.x_root, event.y_root)
            menu.tk_popup(x, y)
        return "break"
