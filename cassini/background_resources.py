"""Per-data-directory process reservations for local background slices."""
import os
import stat
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def reserve(path: Path, *, background: bool):
    """Shared foreground reservations outrank a new exclusive background slice."""
    if os.name != "posix":
        yield not background
        return
    import fcntl

    directory = path.stat()
    if directory.st_uid != os.geteuid() or directory.st_mode & 0o077:
        yield not background
        return
    try:
        fd = os.open(path / "quasar.resource.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError:
        if background or (path / "quasar.resource.lock").is_symlink():
            raise
        # A read-only historical checkout can still report its normal storage error.
        yield True
        return
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077 or info.st_nlink != 1:
            raise OSError("Invalid local reservation file.")
        flags = fcntl.LOCK_EX | fcntl.LOCK_NB if background else fcntl.LOCK_SH
        try:
            fcntl.flock(fd, flags)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def memory_ready() -> bool:
    """Use reliable available-memory telemetry when the host exposes it."""
    try:
        with Path("/proc/meminfo").open(encoding="ascii") as stream:
            for line in stream:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) >= 256 * 1024
    except (OSError, ValueError, IndexError):
        pass
    return True
