"""Portable checks for Windows packaging inputs. Compiler acceptance is native-only."""
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = runpy.run_path(str(ROOT / "packaging/windows/preflight.py"))


def test_windows_version_metadata_matches_repository(tmp_path):
    release = PREFLIGHT["version"](ROOT)
    metadata = tmp_path / "version.txt"
    PREFLIGHT["write_metadata"](metadata, release)
    assert f"ProductVersion', '{release}'" in metadata.read_text(encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.0.999"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="same numeric version"):
        PREFLIGHT["version"](tmp_path)


def test_windows_branding_accepts_current_asset_and_can_fall_back(tmp_path):
    valid_icon = PREFLIGHT["valid_icon"]
    current = ROOT / "packaging/windows/skevro.ico"
    assert valid_icon(current)
    missing = tmp_path / "missing.ico"
    assert not valid_icon(missing)
    missing.write_bytes(current.read_bytes()[:25])
    assert not valid_icon(missing)
