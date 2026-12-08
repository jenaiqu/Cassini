"""Validate release inputs before invoking the Windows freezing tools."""
import platform
import re
import sqlite3
import struct
import sys
import tomllib
from contextlib import closing
from pathlib import Path

from cassini import __version__


def version(root: Path) -> str:
    with (root / "pyproject.toml").open("rb") as stream:
        declared = tomllib.load(stream)["project"]["version"]
    if declared != __version__ or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", declared):
        raise ValueError("pyproject.toml and cassini.__version__ must have the same numeric version.")
    if any(int(part) > 65535 for part in declared.split(".")):
        raise ValueError("Windows file version components must fit in 16 bits.")
    return declared


def write_metadata(target: Path, release: str) -> None:
    """Write PyInstaller's Windows version-info input."""
    parts = tuple(map(int, release.split("."))) + (0,)
    target.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={parts}, prodvers={parts},
    mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'SKEVRO desktop'),
    StringStruct('FileVersion', '{release}'),
    StringStruct('ProductName', 'SKEVRO'),
    StringStruct('ProductVersion', '{release}'),
    StringStruct('OriginalFilename', 'SKEVRO.exe')
  ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")


def valid_icon(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            head = stream.read(6)
            if len(head) != 6:
                return False
            reserved, kind, count = struct.unpack("<HHH", head)
            if reserved or kind != 1 or not 1 <= count <= 32:
                return False
            size = path.stat().st_size
            for _ in range(count):
                entry = stream.read(16)
                if len(entry) != 16:
                    return False
                length, offset = struct.unpack("<II", entry[8:])
                if length == 0 or offset < 6 + 16 * count or offset + length > size:
                    return False
            return True
    except OSError:
        return False


def main() -> None:
    root = Path.cwd()
    if (sys.platform != "win32" or sys.maxsize <= 2**32 or sys.version_info[:2] != (3, 12)
            or platform.machine().lower() not in ("amd64", "x86_64")):
        raise SystemExit("Use a Windows x64 build host and Python 3.12 x64 with Tcl/Tk on the build host.")
    try:
        import tkinter
    except ImportError:
        raise SystemExit("Install the Tcl/Tk component of Python on the build host.") from None
    try:
        tkinter.Tcl().eval("package require Tcl")
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE fixture USING fts5(content)")
        release = version(root)
        write_metadata(Path(sys.argv[1]), release)
    except (OSError, ValueError, sqlite3.Error, tkinter.TclError) as error:
        raise SystemExit(f"SKEVRO preflight failed: {error}") from None
    print(release)
    print("custom" if valid_icon(Path(sys.argv[2])) else "default")


if __name__ == "__main__":
    main()
