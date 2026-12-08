"""Portable checks on the isolated packaging-only launcher path."""
import runpy
import sys
from pathlib import Path

import pytest

from skevro.core import DesktopCore

LAUNCHER = Path(__file__).resolve().parents[1] / "packaging/windows/launcher.py"


def test_source_run_cannot_satisfy_packaged_smoke():
    assert runpy.run_path(str(LAUNCHER))["packaged_smoke"]() == 2


@pytest.mark.parametrize(("bundled_tcl", "expected"), [(True, 0), (False, 3)])
def test_packaged_smoke_checks_tcl_origin_and_uses_disposable_profile(tmp_path, monkeypatch, bundled_tcl, expected):
    import tkinter

    bundle = tmp_path / "bundle"
    library = (bundle if bundled_tcl else tmp_path / "external") / "tcl"
    locations = []
    diagnostics = DesktopCore.diagnostics

    def see_profile(core):
        locations.append(core.data)
        return diagnostics(core)

    class Tcl:
        def eval(self, query):
            assert query == "info library"
            return str(library)

    monkeypatch.setattr(tkinter, "Tcl", Tcl)
    monkeypatch.setattr(DesktopCore, "diagnostics", see_profile)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    assert runpy.run_path(str(LAUNCHER))["packaged_smoke"]() == expected
    assert len(locations) == int(bundled_tcl)
    assert all(not path.exists() for path in locations)
