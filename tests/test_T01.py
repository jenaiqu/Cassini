import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "tools" / "check_size.py"


def run_check(path):
    return subprocess.run(
        [sys.executable, str(CHECK), str(path)], capture_output=True, text=True
    )


def test_package_has_version():
    import cassini

    assert re.fullmatch(r"\d+\.\d+\.\d+", cassini.__version__)


def test_pyproject_settings():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["name"] == "cassini"
    assert data["project"]["requires-python"].startswith(">=3.11")
    assert "tests" in data["tool"]["pytest"]["ini_options"]["testpaths"]
    assert data["tool"]["ruff"]["lint"]["select"] == ["E4", "E7", "E9", "F"]


def test_gitignore_protects_secrets_and_junk():
    lines = {line.strip() for line in (ROOT / ".gitignore").read_text().splitlines()}
    assert {".env", "__pycache__/", ".venv/", "*.db"} <= lines


def test_env_example_has_only_empty_keys():
    text = (ROOT / ".env.example").read_text()
    entries = dict(
        line.split("=", 1)
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )
    assert {"GROQ_API_KEY", "NVIDIA_API_KEY"} <= set(entries)
    assert all(value.strip() == "" for value in entries.values())


def test_size_check_accepts_small_code(tmp_path):
    (tmp_path / "ok.py").write_text("def f():\n    return 1\n")
    assert run_check(tmp_path).returncode == 0


def test_size_check_flags_long_function(tmp_path):
    body = "\n".join(f"    x = {i}" for i in range(45))
    (tmp_path / "long_fn.py").write_text("def f():\n" + body + "\n    return x\n")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "long_fn.py" in result.stdout


def test_size_check_flags_long_file(tmp_path):
    (tmp_path / "big.py").write_text("\n".join(f"x{i} = {i}" for i in range(301)) + "\n")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "big.py" in result.stdout


def test_size_check_accepts_exact_limits(tmp_path):
    body = "\n".join(f"    x = {i}" for i in range(39))
    (tmp_path / "edge.py").write_text("def f():\n" + body + "\n")
    assert run_check(tmp_path).returncode == 0


def test_size_check_rejects_missing_path(tmp_path):
    assert run_check(tmp_path / "nope").returncode == 2


def test_repo_code_passes_size_check():
    result = run_check(ROOT / "cassini")
    assert result.returncode == 0, result.stdout
