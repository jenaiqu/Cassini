"""HKCU startup registration for an installed Quasar package."""
import hashlib
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from cassini.op_contracts import OperationError

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _local_absolute(path: Path) -> bool:
    return (path.is_absolute() and not path.drive.startswith("\\")
            and all(":" not in part for part in path.parts[1:]))


def registration(data: Path, config: Path) -> tuple[str, str]:
    executable = Path(sys.executable)
    if sys.platform != "win32":
        executable = executable.resolve()
    candidates = (executable, data.absolute(), config.absolute())
    for path in candidates:
        _check_path(path)
    if sys.platform == "win32" and (executable.suffix.lower() != ".exe" or not executable.is_file()):
        raise OperationError("Windows startup requires an existing Python executable.")
    paths = tuple(str(path.resolve()) for path in candidates)
    data = Path(paths[1])
    args = [paths[0], "-I", "-m", "cassini", "--data-dir", paths[1], "--config", paths[2],
            "background", "start", "--automatic"]
    command = subprocess.list2cmdline(args)
    if len(command.encode("utf-16-le")) // 2 > 260:
        raise OperationError("Windows startup command exceeds the Run value length limit.")
    key = hashlib.sha256(str(data).casefold().encode()).hexdigest()[:16]
    return f"Quasar-{key}", command


def _check_path(path: Path) -> None:
    if not _local_absolute(path) or any(c in '"%' or ord(c) < 32 for c in str(path)):
        raise OperationError("Unsupported Windows startup path.")
    for candidate in (path, *path.parents):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise OperationError("Startup paths cannot traverse symbolic links or reparse points.")


@contextmanager
def registry():
    import winreg

    try:
        yield winreg
    except OSError:
        raise OperationError("Windows startup registry access or verification failed.") from None


def _value_state(reg, key, name, expected):
    try:
        value, kind = reg.QueryValueEx(key, name)
    except FileNotFoundError:
        return "absent"
    return "registered" if value == expected and kind == reg.REG_SZ else "conflict"


def state(reg, name: str, expected: str, *, key_path: str = RUN_KEY) -> str:
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key_path, access=reg.KEY_QUERY_VALUE) as key:
            return _value_state(reg, key, name, expected)
    except FileNotFoundError:
        return "absent"


def change(reg, name: str, expected: str, wanted: str, *, key_path: str = RUN_KEY) -> None:
    open_key = reg.OpenKey if wanted == "absent" else reg.CreateKeyEx
    access = reg.KEY_SET_VALUE | reg.KEY_QUERY_VALUE
    with open_key(reg.HKEY_CURRENT_USER, key_path, access=access) as key:
        current = _value_state(reg, key, name, expected)
        if current == wanted:
            return
        if current == "conflict":
            raise OperationError("A different startup entry appeared before the registry update.")
        if wanted == "absent":
            reg.DeleteValue(key, name)
        else:
            reg.SetValueEx(key, name, 0, reg.REG_SZ, expected)
        reg.FlushKey(key)
