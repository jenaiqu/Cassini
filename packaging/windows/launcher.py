"""PyInstaller's windowed entry point and isolated packaged-runtime check."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def packaged_smoke() -> int:
    import sqlite3
    import tkinter
    from contextlib import closing

    from skevro.brand import ASSETS, COLS, ROWS, artwork
    from skevro.core import DesktopCore

    if not getattr(sys, "frozen", False):
        return 2
    bundle = Path(sys._MEIPASS)
    library = Path(tkinter.Tcl().eval("info library"))
    if not library.resolve().is_relative_to(bundle.resolve()):
        return 3
    with TemporaryDirectory(prefix="skevro-smoke-") as temp:
        profile = Path(temp)
        core = DesktopCore(profile / "data", profile / "absent.toml")
        if core.diagnostics()["core"] != "ready":
            return 4
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE smoke USING fts5(content)")
    frame = artwork()["poses"]["draw"]["text"]
    if len(frame) != ROWS or any(len(row) != COLS for row in frame):
        return 5
    if not (ASSETS / "archer-mark.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        return 6
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--packaged-smoke"]:
        raise SystemExit(packaged_smoke())
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.SetProcessDPIAware()
    from skevro.app import main

    main()
