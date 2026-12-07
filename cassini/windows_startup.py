"""HKCU startup registration for an installed Quasar package."""
import hashlib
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
    data = data.resolve()
    paths = (sys.executable, str(data), str(config.resolve()))
    if any(not _local_absolute(Path(path)) or any(c in path for c in '"%\r\n\0') for path in paths):
        raise OperationError("Unsupported Windows startup path.")
    args = [paths[0], "-I", "-m", "cassini", "--data-dir", paths[1], "--config", paths[2],
            "background", "start", "--automatic"]
    command = subprocess.list2cmdline(args)
    if len(command.encode("utf-16-le")) // 2 > 260:
        raise OperationError("Windows startup command exceeds the Run value length limit.")
    key = hashlib.sha256(str(data).casefold().encode()).hexdigest()[:16]
    return f"Quasar-{key}", command


@contextmanager
def registry():
    import winreg

    try:
        yield winreg
    except OSError:
        raise OperationError("Windows startup registry access or verification failed.") from None


def state(reg, name: str, expected: str, *, key_path: str = RUN_KEY) -> str:
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key_path, access=reg.KEY_QUERY_VALUE) as key:
            value, kind = reg.QueryValueEx(key, name)
    except FileNotFoundError:
        return "absent"
    return "registered" if value == expected and kind == reg.REG_SZ else "conflict"


def change(reg, name: str, expected: str, wanted: str, *, key_path: str = RUN_KEY) -> None:
    open_key = reg.OpenKey if wanted == "absent" else reg.CreateKeyEx
    with open_key(reg.HKEY_CURRENT_USER, key_path, access=reg.KEY_SET_VALUE) as key:
        if wanted == "absent":
            reg.DeleteValue(key, name)
        else:
            reg.SetValueEx(key, name, 0, reg.REG_SZ, expected)
        reg.FlushKey(key)
