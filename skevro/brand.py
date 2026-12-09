"""The approved ASCII archer and its fixed-grid startup animation."""
import json
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import font

from skevro.widgets import BLACK, MONO

ASSETS = Path(__file__).with_name("assets")
COLS, ROWS = 88, 44
DURATION = 1640


@lru_cache(maxsize=1)
def artwork() -> dict:
    return json.loads((ASSETS / "archer.json").read_text(encoding="ascii"))


def set_brand(app) -> None:
    app.brand_mark = tk.PhotoImage(master=app.root, file=ASSETS / "archer-mark.png")
    app.root.iconphoto(True, app.brand_mark)


def frame_at(milliseconds: float) -> tuple[str, int]:
    if milliseconds < 420:
        return "assemble", min(100, 20 + 8 * int(milliseconds // 42))
    if milliseconds < 570:
        return "assemble", 100
    if milliseconds < 810:
        return "raise", 100
    if milliseconds < 1200:
        return "draw", 100
    if milliseconds < 1340:
        return "release", 100
    return "draw", 100


@lru_cache(maxsize=16)
def layers(pose: str, shown: int) -> tuple:
    art = artwork()
    grid = art["poses"][pose]
    rows = []
    for y, (text, tones) in enumerate(zip(grid["text"], grid["tones"], strict=True)):
        for i, color in enumerate(art["palette"]):
            shade = str(i)
            line = "".join(char if tone == shade and (x*53 + y*29) % 100 < shown else " "
                           for x, (char, tone) in enumerate(zip(text, tones, strict=True)))
            ink = line.strip()
            if ink:
                rows.append((len(line) - len(line.lstrip()), y, line.rstrip().lstrip(), color))
    return tuple(rows)


class Archer(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=BLACK, highlightthickness=0, width=1, height=1)
        preferred = "Consolas" if self.tk.call("tk", "windowingsystem") == "win32" else "DejaVu Sans Mono"
        family = preferred if preferred in font.families(self) else font.nametofont(MONO, self).actual("family")
        self.face = font.Font(root=self, family=family, size=-9)
        self.pose = None
        self.bind("<Configure>", lambda _: self.redraw())

    def frame(self, progress: float) -> None:
        pose = frame_at(progress * DURATION)
        if pose != self.pose:
            self.pose = pose
            self.redraw()

    def redraw(self) -> None:
        if self.pose is None:
            return
        width, height = self.winfo_width(), self.winfo_height()
        if width < COLS or height < ROWS:
            return
        # Tk's font metrics vary by platform. Always fit all rows and columns.
        size = min(24, int(min(width / COLS / .6, height / ROWS)))
        while True:
            self.face.configure(size=-size)
            advance, line_height = self.face.measure("0"), size
            if COLS * advance + 4 <= width and ROWS * line_height + 4 <= height:
                break
            if size == 1:
                return
            size -= 1
        left, top = (width - COLS * advance) // 2, (height - ROWS * line_height) // 2
        self.delete("archer")
        for x, y, text, color in layers(*self.pose):
            self.create_text(left+x*advance, top+(y+.5)*line_height, text=text, fill=color,
                             anchor="w", font=self.face, tags="archer")
