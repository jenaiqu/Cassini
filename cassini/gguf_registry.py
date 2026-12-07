"""Inspect and register existing GGUF paths without copying weights."""
import hashlib
import os
import stat
import struct
from pathlib import Path
from uuid import uuid4

from cassini.local_models import ModelError
from cassini.model_settings import state


def _windows_local_file(path: Path) -> None:
    import ctypes
    from ctypes import wintypes

    if not path.drive or path.drive.startswith("\\") or any(":" in part for part in path.parts[1:]):
        raise ModelError("Use a GGUF file on a local Windows volume.")
    drive_type = ctypes.WinDLL("kernel32").GetDriveTypeW
    drive_type.argtypes = [wintypes.LPCWSTR]
    drive_type.restype = wintypes.UINT
    if drive_type(path.anchor) not in (2, 3, 5, 6):
        raise ModelError("Use a GGUF file on a local Windows volume.")
    for part in (*reversed(path.parents), path):
        if part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ModelError("GGUF paths cannot traverse Windows reparse points.")


def inspect_file(path: Path, *, checksum: bool = False) -> dict:
    try:
        path = path.expanduser().absolute()
        if os.name == "nt":
            _windows_local_file(path)
        path = path.resolve(strict=True)
        if not path.is_file() or path.suffix.lower() != ".gguf":
            raise ModelError("Choose a readable .gguf file.")
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            header = stream.read(24)
            if not stat.S_ISREG(info.st_mode) or len(header) != 24 or header[:4] != b"GGUF":
                raise ModelError("The file has an invalid or truncated GGUF header.")
            version, tensors, metadata = struct.unpack("<IQQ", header[4:])
            if version not in (2, 3) or tensors == 0 or info.st_size < 24 + tensors*32 + metadata*13:
                raise ModelError("The GGUF version or file length is unsupported.")
            sha256 = None
            if checksum:
                stream.seek(0)
                sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
            after = path.stat()
            if (not os.path.samestat(info, after)
                    or (after.st_size, after.st_mtime_ns) != (info.st_size, info.st_mtime_ns)):
                raise ModelError("The GGUF file changed during inspection.")
    except OSError:
        raise ModelError("The GGUF file is missing or cannot be read.") from None
    return dict(path=str(path), size_bytes=info.st_size, modified_ns=info.st_mtime_ns,
                version=version, sha256=sha256)


def register(directory: Path, path: Path, *, checksum: bool = False) -> dict:
    entry = dict(inspect_file(path, checksum=checksum), id=uuid4().hex)

    def save(document):
        records = document.setdefault("gguf", {})
        for record in records.values():
            if (os.path.normcase(record["path"]) == os.path.normcase(entry["path"])
                    or (entry["sha256"] and entry["sha256"] == record["sha256"])):
                raise ModelError("This GGUF is already registered. Use models status to find its ID.")
        records[entry["id"]] = entry

    state(directory, save)
    return entry


def remove(directory: Path, key: str) -> dict:
    def forget(document):
        if document.get("active", {}).get("gguf") == key:
            raise ModelError("Disconnect the primary model before removing its GGUF registration.")
        if key not in document.get("gguf", {}):
            raise ModelError("No GGUF registration has this ID.")
        del document["gguf"][key]

    state(directory, forget)
    return dict(removed=key)


def file_status(entry: dict) -> str:
    try:
        current = inspect_file(Path(entry["path"]))
    except ModelError:
        return "missing_or_invalid"
    return "header_valid" if all(current[k] == entry[k] for k in ("size_bytes", "modified_ns")) else "changed"
