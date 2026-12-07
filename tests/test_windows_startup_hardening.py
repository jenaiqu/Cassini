from contextlib import nullcontext
from pathlib import PureWindowsPath
from types import SimpleNamespace

import pytest

from cassini import windows_startup
from cassini.op_contracts import OperationError


@pytest.mark.parametrize("path", [r"\\host\share\file", r"C:\model.gguf:hidden", r"C:relative"])
def test_windows_startup_rejects_remote_device_and_relative_paths(path):
    assert not windows_startup._local_absolute(PureWindowsPath(path))


def test_registry_mutation_rechecks_value_under_write_handle():
    reg = SimpleNamespace(HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, KEY_QUERY_VALUE=4, REG_SZ=1)
    reg.OpenKey = reg.CreateKeyEx = lambda *_args, **_kw: nullcontext("current key")
    reg.QueryValueEx = lambda *_args: ("conflicting command", reg.REG_SZ)
    for wanted in ("registered", "absent"):
        with pytest.raises(OperationError, match="different startup entry"):
            windows_startup.change(reg, "Quasar", "approved command", wanted)
