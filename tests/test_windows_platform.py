"""Platform contract checks. Registry writes in these tests are always in memory."""
import ctypes
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from cassini import background_resources, native_startup, windows_resources, windows_startup
from cassini.op_contracts import OperationError
from cassini.windows_storage import private_descriptor


def test_windows_telemetry_pressure_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(background_resources, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(background_resources.time, "sleep", lambda _: None)
    disk = [128 * background_resources.MIB]
    memory = [512 * background_resources.MIB]
    monkeypatch.setattr(windows_resources, "available_memory", lambda: memory[0])
    monkeypatch.setattr(background_resources.shutil, "disk_usage", lambda _: SimpleNamespace(free=disk[0]))
    clock = iter([0, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6])
    monkeypatch.setattr(background_resources.time, "monotonic", lambda: next(clock))
    counters = iter([(100, 20), (200, 100), None, (200, 100), (300, 101),
                     (300, 101), (400, 181), (400, 181), (500, 261), (500, 261), (600, 341)])
    monkeypatch.setattr(windows_resources, "cpu_counters", lambda: next(counters))
    path = tmp_path / "conversations.db"
    for _ in range(3):  # Stale, missing CPU, high CPU.
        assert not background_resources.resource_ready(path)
    memory[0] = None
    assert not background_resources.resource_ready(path)
    memory[0], disk[0] = 512 * background_resources.MIB, 0
    assert not background_resources.resource_ready(path)
    disk[0] = 128 * background_resources.MIB
    assert background_resources.resource_ready(path)


def test_windows_native_counter_layout(monkeypatch):
    def times(idle, kernel, user):
        for output, high, low in [(idle, 1, 20), (kernel, 2, 40), (user, 1, 10)]:
            output._obj.dwHighDateTime, output._obj.dwLowDateTime = high, low
        return 1

    def memory(output):
        assert output._obj.length == 64
        output._obj.available_physical = 123456789
        return 1

    dll = SimpleNamespace(GetSystemTimes=times, GlobalMemoryStatusEx=memory)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *_a, **_kw: dll, raising=False)
    assert windows_resources.cpu_counters() == ((3 << 32) + 50, (1 << 32) + 20)
    assert windows_resources.available_memory() == 123456789


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows kernel APIs")
def test_native_windows_measurements():
    first = windows_resources.cpu_counters()
    assert first is not None and 0 <= first[1] <= first[0]
    assert windows_resources.available_memory() > 0


def test_windows_startup_status_and_interrupted_update(tmp_path, monkeypatch):
    values = {}
    active = [False]
    consent = []
    reg = SimpleNamespace(HKEY_CURRENT_USER="owner", KEY_QUERY_VALUE=1, KEY_SET_VALUE=2, REG_SZ=1)
    reg.OpenKey = reg.CreateKeyEx = lambda *_args, **_kwargs: nullcontext(None)

    def query(_key, name):
        if name not in values:
            raise FileNotFoundError
        return values[name]

    def interrupted(_key):
        raise OSError("fixture interruption after update")

    reg.QueryValueEx = query
    reg.SetValueEx = lambda key, name, reserved, kind, value: values.update({name: (value, kind)})
    reg.DeleteValue = lambda key, name: values.pop(name)
    reg.FlushKey = interrupted
    monkeypatch.setitem(sys.modules, "winreg", reg)
    monkeypatch.setattr(native_startup, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(native_startup, "require_private", lambda _: None)
    monkeypatch.setattr(native_startup, "confirm_terminal", lambda *_: consent.append(True) or True)
    # The strings are never opened; keep them within the real Run value limit.
    data = Path(tmp_path.anchor) / "Quasar fixture"
    service = SimpleNamespace(ops=SimpleNamespace(store=SimpleNamespace(path=data/"conversations.db")),
                              status=lambda: {"automatic": active[0]})
    config = data / "config.toml"

    def call(action):
        return native_startup.native(service, config, action)

    assert call("startup-status") == {"state": "absent", "automatic": False}
    with pytest.raises(OperationError, match="Enable"):
        call("install-startup")
    active[0] = True
    with pytest.raises(OperationError, match="registry"):
        call("install-startup")
    assert call("startup-status") == {"state": "registered", "automatic": True}
    assert call("install-startup") == {"state": "registered"}
    assert len(consent) == 1
    reg.FlushKey = lambda _: None
    assert call("remove-startup") == call("remove-startup") == {"state": "absent"}
    assert len(consent) == 2 and values == {}
    name, command = windows_startup.registration(data, config)
    assert "-I -m cassini " in command
    values[name] = ("foreign entry", reg.REG_SZ)
    with pytest.raises(OperationError, match="different startup entry"):
        call("remove-startup")
    assert values[name][0] == "foreign entry"


@pytest.mark.parametrize(("descriptor", "private"), [
    ("O:{sid}D:P(A;OICI;FA;;;{sid})(A;OICI;FA;;;SY)", True),
    ("O:{sid}D:AI(A;OICI;FA;;;{sid})", False),
    ("O:{sid}D:P(A;;FA;;;{sid})(A;;FR;;;BU)", False),
    ("O:{sid}D:P(A;;FA;;;WD)", False),
    ("O:{sid}D:PNO_ACCESS_CONTROL", False),
    ("O:S-1-5-21-7D:P(A;;FA;;;{sid})", False),
    ("O:{sid}D:P(A;;FA;;;{sid})(XA;;FR;;;WD;(@User.Title == \"x\"))", False),
])
def test_private_acl_requires_owner_and_rejects_broad_or_unknown_entries(descriptor, private):
    owner = "S-1-5-21-4"
    assert private_descriptor(descriptor.format(sid=owner), owner, directory=True) is private


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows filesystem security descriptors")
def test_native_acl_query_rejects_unrelated_expected_owner(tmp_path):
    from cassini.windows_storage import _descriptor, private_path

    path = tmp_path / "disposable.db"
    path.touch()
    assert _descriptor(path).startswith("O:")
    assert not private_path(path, "S-1-5-21-0-0-0-0")
