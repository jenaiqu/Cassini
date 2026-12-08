"""Process ownership and recoverable desktop-only preferences."""
import ctypes
import hashlib
import json
import os
import re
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
    fd = os.open(data / "skevro.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AlreadyOpen("SKEVRO is already open for this workspace.") from None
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
    return dict(dock="right" if value.get("dock") == "right" else "bottom",
                right_split=right_split if type(right_split) is int and 220 <= right_split <= 4000 else 625,
                space=space if space in WORKSPACES else "Core",
                tab=tab if tab in TABS else "Events",
                split=split if type(split) is int and 220 <= split <= 4000 else 480,
                geometry=geometry if isinstance(geometry, str) and re.fullmatch(
                    r"[0-9]{3,4}x[0-9]{3,4}", geometry) else "1120x760",
                conversation=conversation if isinstance(conversation, str) and re.fullmatch(
                    r"[0-9a-f]{32}", conversation) else None,
                compact=value.get("compact") is True, reduced=value.get("reduced") is True,
                console=value.get("console") is not False, onboarded=value.get("onboarded") is True)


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
