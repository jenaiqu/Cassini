"""Explicit per-user Linux desktop registration. Other hosts fail closed."""
import hashlib
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from cassini.op_contracts import OperationError
from cassini.op_execution import confirm_terminal, require_private


def _registration(service, config: Path) -> tuple[Path, str]:
    if not sys.platform.startswith("linux"):
        raise OperationError("Native startup registration is unavailable on this platform.")
    home = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    directory = home / "autostart"
    if not directory.is_absolute():
        raise OperationError("Startup directory must be absolute.")
    data = service.ops.store.path.parent.resolve()
    key = hashlib.sha256(os.fsencode(data)).hexdigest()[:16]
    args = [sys.executable,"-m","cassini","--data-dir",str(data),"--config",str(config.resolve()),
            "background","start","--automatic"]
    if not all(re.fullmatch(r"[A-Za-z0-9_./:+ -]+", arg) for arg in args):
        raise OperationError("Startup path contains unsupported characters.")
    command = " ".join(f'"{arg}"' if " " in arg else arg for arg in args)
    # A checkout may be used without installing the Python package.
    checkout = Path(__file__).resolve().parents[1]
    if not re.fullmatch(r"[A-Za-z0-9_./:+ -]+",str(checkout)):
        raise OperationError("Checkout path contains unsupported characters.")
    return directory / f"quasar-{key}.desktop", (
        f"[Desktop Entry]\nType=Application\nName=Quasar\nPath={checkout}\nExec={command}\n"
    )


def _state(path, expected):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        return "conflict"
    try:
        with path.open(encoding="utf-8") as stream:
            return "registered" if stream.read(len(expected)+1) == expected else "conflict"
    except FileNotFoundError:
        return "absent"


def native(service, config: Path, action: str) -> dict:
    path, expected = _registration(service,config)
    if action != "startup-status":
        require_private(service.ops.store)
        _owner_directories(path)
    state = _state(path,expected)
    if action == "startup-status":
        return dict(state=state,automatic=bool(service.status()["automatic"]))
    wanted = "registered" if action == "install-startup" else "absent"
    if state == wanted:
        return dict(state=state)
    if state == "conflict":
        raise OperationError("A different startup entry already occupies this location.")
    if wanted == "registered" and not service.status()["automatic"]:
        raise OperationError("Enable Quasar automatic launch before installing a startup entry.")
    if not confirm_terminal(dict(path=str(path),action=action), "Review per-user desktop startup change"):
        raise OperationError("Owner declined startup registration change.")
    _owner_directories(path)
    if wanted == "registered" and not service.status()["automatic"]:
        raise OperationError("Automatic launch approval changed.")
    if _state(path,expected) != state:
        raise OperationError("Startup entry changed during confirmation.")
    if wanted == "absent":
        path.unlink()
    else:
        _write(path,expected)
    if _state(path,expected) != wanted:
        raise OperationError("Startup registration verification failed.")
    return dict(state=wanted)


def _owner_directories(path):
    for directory in path.parents:
        if directory.is_symlink():
            raise OperationError("Startup directory is not owner controlled.")
        if not directory.exists():
            continue
        info = directory.stat()
        if (not directory.is_dir() or info.st_uid not in (0, os.geteuid())
                or (info.st_mode & 0o022 and not info.st_mode & 0o1000)):
            raise OperationError("Startup directory is not owner controlled.")


def _write(path, expected):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _owner_directories(path)
    with NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent) as stream:
        stream.write(expected)
        stream.flush()
        os.fsync(stream.fileno())
        os.link(stream.name,path,follow_symlinks=False)
