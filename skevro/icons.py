"""Single-stroke workstation glyphs rendered with native Tk images."""
import tkinter as tk

from skevro.theme import ACCENT, MUTED

PATHS = (
    (((1, 2), (12, 2), (12, 10), (6, 10), (3, 13), (3, 10), (1, 10), (1, 2)),
     ((4, 5), (9, 5)), ((4, 7), (7, 7))),
    (((1, 8), (4, 8), (6, 3), (8, 11), (10, 6), (13, 6)),),
    (((7, 2), (2, 7), (7, 12), (12, 7), (7, 2)), ((2, 7), (12, 7)), ((7, 2), (7, 12))),
    (((1, 4), (5, 4), (6, 5), (12, 5), (12, 12), (1, 12), (1, 4)),),
    (((2, 3), (12, 3)), ((2, 7), (12, 7)), ((2, 11), (12, 11)),
     ((5, 2), (5, 4)), ((9, 6), (9, 8)), ((5, 10), (5, 12))),
)


def nav_icon(root, index: int, *, active: bool = False) -> tk.PhotoImage:
    picture = tk.PhotoImage(master=root, width=15, height=15)
    color = ACCENT if active else MUTED
    for path in PATHS[index]:
        for (x, y), (end_x, end_y) in zip(path, path[1:]):
            steps = max(abs(end_x-x), abs(end_y-y), 1)
            for step in range(steps+1):
                picture.put(color, (round(x+(end_x-x)*step/steps), round(y+(end_y-y)*step/steps)))
    return picture
