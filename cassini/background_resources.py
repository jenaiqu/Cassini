"""Per-data-directory process reservations for local background slices."""
import os
import shutil
import stat
import time
from contextlib import contextmanager
from dataclasses import dataclass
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


MIB = 1024 * 1024
MAX_TELEMETRY_AGE = 5
CPU_SAMPLE_INTERVAL = 0.02


@dataclass(frozen=True)
class Telemetry:
    started_at: float
    cpu_percent: float | None
    available_memory: int | None
    available_disk: int | None

    def permits_work(self, now: float) -> bool:
        return (
            0 <= now - self.started_at <= MAX_TELEMETRY_AGE
            and self.cpu_percent is not None and 0 <= self.cpu_percent < 95
            and self.available_memory is not None and self.available_memory >= 256 * MIB
            and self.available_disk is not None and self.available_disk >= 64 * MIB
        )


def _cpu_counters() -> tuple[int, int] | None:
    try:
        if os.name == "nt":
            from cassini.windows_resources import cpu_counters

            return cpu_counters()
        with Path("/proc/stat").open(encoding="ascii") as stream:
            name, *fields = stream.readline().split()
        if name != "cpu" or len(fields) < 8:
            return None
        # Guest time is already included in user/nice. Count steal as pressure.
        counters = [int(value) for value in fields[:8]]
        if min(counters) >= 0:
            return sum(counters), counters[3] + counters[4]
    except (OSError, ValueError):
        pass
    return None


def _cpu_percent() -> float | None:
    before = _cpu_counters()
    if before is None:
        return None
    time.sleep(CPU_SAMPLE_INTERVAL)
    after = _cpu_counters()
    if after is not None:
        elapsed, idle = after[0]-before[0], after[1]-before[1]
        if elapsed > 0 and 0 <= idle <= elapsed:
            return 100 * (elapsed-idle) / elapsed
    return None


def _available_memory() -> int | None:
    try:
        if os.name == "nt":
            from cassini.windows_resources import available_memory

            return available_memory()
        with Path("/proc/meminfo").open(encoding="ascii") as stream:
            for line in stream:
                if line.startswith("MemAvailable:"):
                    _, amount, unit = line.split()
                    return int(amount) * 1024 if unit == "kB" else None
    except (OSError, ValueError):
        pass
    return None


def sample_telemetry(path: Path) -> Telemetry:
    started = time.monotonic()
    cpu = _cpu_percent()
    memory = _available_memory()
    try:
        disk = shutil.disk_usage(path.parent).free
    except OSError:
        disk = None
    return Telemetry(started, cpu, memory, disk)


def resource_ready(path: Path) -> bool:
    snapshot = sample_telemetry(path)
    return snapshot.permits_work(time.monotonic())
