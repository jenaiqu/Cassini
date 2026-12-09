"""Process ownership and recoverable desktop-only preferences."""
import ctypes
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

WORKSPACES = ("Core", "Operations", "Knowledge", "Projects", "Systems")
TABS = ("Events", "Code", "Terminal", "Diagnostics")


class AlreadyOpen(OSError):
    pass


@contextmanager
def single_instance(data: Path):
    if os.name == "nt":
        with _windows_mutex(data):
            yield
        return
    import fcntl

    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = data / "skevro.lock"
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise OSError("SKEVRO requires a private, unshared lock file.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AlreadyOpen("SKEVRO is already open for this workspace.") from None
        if not os.path.samestat(info, lock.lstat()):
            raise OSError("The SKEVRO lock file changed while opening the workspace.")
        yield
    finally:
        os.close(fd)


@contextmanager
def _windows_mutex(data: Path):
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    key = hashlib.sha256(os.path.normcase(str(data.resolve())).encode()).hexdigest()
    handle = create(None, False, f"Global\\SKEVRO-{key}")
    error = ctypes.get_last_error()
    if not handle:
        raise OSError("Could not reserve this SKEVRO workspace.")
    try:
        if error == 183:
            raise AlreadyOpen("SKEVRO is already open for this workspace.")
        yield
    finally:
        close(handle)


def load_layout(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as stream:
            value = json.loads(stream.read(8193))
        if not isinstance(value, dict):
            value = {}
    except (OSError, ValueError, RecursionError):
        value = {}
    return checked_layout(value)


def checked_layout(value: dict) -> dict:
    space, tab = value.get("space"), value.get("tab")
    split, geometry = value.get("split"), value.get("geometry")
    conversation = value.get("conversation")
    right_split = value.get("right_split")
    inspector_width = value.get("inspector_width")
    position = value.get("position")
    if (not isinstance(position, (list, tuple)) or len(position) != 2
            or any(type(axis) is not int or not 0 <= axis <= 16000 for axis in position)):
        position = None
    if not isinstance(geometry, str) or not re.fullmatch(r"[0-9]{3,4}x[0-9]{3,4}", geometry):
        geometry = "1120x760"
    width, height = map(int, geometry.split("x"))
    if width < 640 or height < 400:
        geometry = "1120x760"
    return dict(inspector=value.get("inspector") is not False,
                inspector_width=inspector_width if type(inspector_width) is int and 135 <= inspector_width <= 340 else 190,
                dock="right" if value.get("dock") == "right" else "bottom",
                right_split=right_split if type(right_split) is int and 220 <= right_split <= 4000 else 625,
                space=space if space in WORKSPACES else "Core",
                tab=tab if tab in TABS else "Events",
                split=split if type(split) is int and 220 <= split <= 4000 else 480,
                geometry=geometry, position=position,
                conversation=conversation if isinstance(conversation, str) and re.fullmatch(
                    r"[0-9a-f]{32}", conversation) else None,
                compact=value.get("compact") is True, reduced=value.get("reduced") is True,
                remember_draft=value.get("remember_draft") is True,
                full_intro=value.get("full_intro") is True,
                console=value.get("console") is not False, onboarded=value.get("onboarded") is True)


def window_geometry(layout: dict, screen_width: int, screen_height: int) -> str:
    width, height = map(int, layout["geometry"].split("x"))
    width, height = min(width, screen_width), min(height, max(1, screen_height - 52))
    size = f"{width}x{height}"
    if layout["position"] is not None:
        x, y = layout["position"]
        if x + width <= screen_width and y + height + 52 <= screen_height:
            return f"{size}+{x}+{y}"
    return size


def save_layout(path: Path, value: dict) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(checked_layout(value), stream)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
