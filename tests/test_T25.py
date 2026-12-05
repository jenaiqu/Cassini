import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cli(tmp_path, *args, input_text=None):
    return subprocess.run(
        [sys.executable, "-m", "cassini", "--data-dir", str(tmp_path / "data"),
         "--config", str(tmp_path / "none.toml"), *args],
        cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(ROOT)},
        input=input_text, capture_output=True, text=True, check=False,
    )


def test_cli_admin_commands_work_without_a_model_config(tmp_path):
    created = cli(tmp_path, "memory", "remember", "Use SQLite", "--project", "orbit")
    assert created.returncode == 0, created.stderr
    record = json.loads(created.stdout)
    assert json.loads(cli(tmp_path, "memory", "get", str(record["id"])).stdout) == record
    assert json.loads(cli(tmp_path, "status").stdout)["memories"] == 1
    assert cli(tmp_path, "chat", input_text="").returncode == 0
    assert cli(tmp_path, "version").stdout.startswith("Quasar ")


def test_missing_config_returns_failure_and_keeps_user_request(tmp_path):
    result = cli(tmp_path, "ask", "hello")
    assert result.returncode == 1
    assert "free provider" in result.stderr
    history = json.loads(cli(tmp_path, "conversations", "list").stdout)
    assert len(history) == 1
    turns = json.loads(cli(tmp_path, "conversations", "show", history[0]["id"]).stdout)
    assert turns[0]["request"] == "hello"
    assert turns[0]["status"] == "failed"


def test_reply_terminal_controls_are_not_emitted(capsys):
    from cassini.cli import _emit
    from cassini.contracts import ModelResponse, Usage
    from cassini.runtime_contracts import Outcome

    _emit(Outcome("c", response=ModelResponse("one\x1b[2J\ntwo", Usage(0, 0), "p", "m")))
    assert capsys.readouterr().out == "one[2J\ntwo\n"
