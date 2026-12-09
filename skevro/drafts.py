"""Opt-in local recovery for an unsent draft."""
import ctypes
import json
import os
import re
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile

from cassini.brain_rules import refuse_secrets

MAX_BYTES = 100_000


class _Blob(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("data", ctypes.c_void_p)]


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    transform = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    transform.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_Blob)]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buffer = ctypes.create_string_buffer(data)
    source, output = _Blob(len(data), ctypes.addressof(buffer)), _Blob()
    if not transform(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.data, output.length)
    finally:
        kernel.LocalFree(output.data)


def _private(info, *, directory=False) -> bool:
    return (info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0
            and (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1))


def restore(path: Path) -> tuple[str | None, str] | None:
    try:
        if os.name == "posix" and not _private(path.parent.lstat(), directory=True):
            return None
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as stream:
            if os.name == "posix" and not _private(os.fstat(stream.fileno())):
                return None
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None
        if os.name == "nt":
            data = _dpapi(data, decrypt=True)
        key, text = json.loads(data)
        if isinstance(text, str) and len(text) <= 8192 and (
                key is None or isinstance(key, str) and re.fullmatch(r"[0-9a-f]{32}", key)):
            refuse_secrets(text)
            return key, text
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    return None


def save(path: Path, key: str | None, text: str) -> None:
    if os.name == "posix" and not _private(path.parent.lstat(), directory=True):
        raise OSError("The draft directory is not private.")
    if not text.strip() or len(text) > 8192:
        path.unlink(missing_ok=True)
        return
    refuse_secrets(text)
    data = json.dumps([key, text]).encode("utf-8")
    if os.name == "nt":
        data = _dpapi(data, decrypt=False)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
