import subprocess
import sys
from pathlib import Path

import pytest

from cassini.config import ConfigError, load_config
from cassini.eventlog import EventLog, EventLogError

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "tools" / "check_size.py"
LONG = "def f():\n" + "\n".join(f"    x = {i}" for i in range(45)) + "\n    return x\n"
BASE = (
    '[providers.groq]\nbase_url = "https://api.groq.com/openai/v1"\n'
    'api_key_env = "GROQ_API_KEY"\n'
)


def run_check(path):
    return subprocess.run(
        [sys.executable, str(CHECK), str(path)], capture_output=True, text=True
    )


def load(tmp_path, text):
    path = tmp_path / "cassini.toml"
    path.write_text(text, encoding="utf-8")
    return load_config(path, env={})


def test_size_check_ignores_skip_names_above_the_scanned_folder(tmp_path):
    project = tmp_path / "venv" / "project"
    project.mkdir(parents=True)
    (project / "long.py").write_text(LONG)
    assert run_check(project).returncode == 1


def test_size_check_still_skips_skip_names_inside_the_scanned_folder(tmp_path):
    skipped = tmp_path / ".venv" / "lib"
    skipped.mkdir(parents=True)
    (skipped / "long.py").write_text(LONG)
    assert run_check(tmp_path).returncode == 0


def test_size_check_always_checks_a_single_file(tmp_path):
    folder = tmp_path / "venv"
    folder.mkdir()
    target = folder / "long.py"
    target.write_text(LONG)
    assert run_check(target).returncode == 1


@pytest.mark.parametrize(
    "line", ["rmp = 30", 'token = "x"', 'secret = "x"', 'apikey = "x"', 'password = "x"', "timeout = 5"]
)
def test_unknown_provider_settings_are_rejected(tmp_path, line):
    with pytest.raises(ConfigError, match="groq"):
        load(tmp_path, BASE + line + "\n")


def test_unknown_top_level_table_is_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load(tmp_path, BASE + "\n[extras]\nx = 1\n")


def test_known_settings_still_load(tmp_path):
    cfg = load(tmp_path, BASE + 'paid = false\nrpm = 30\ntpm = 6000\n\n[roles]\nfast = ["groq:m"]\n')
    assert (cfg.providers["groq"].rpm, cfg.providers["groq"].tpm) == (30, 6000)


def test_close_is_idempotent():
    log = EventLog(":memory:")
    log.close()
    log.close()


def test_with_block_survives_an_explicit_close():
    with EventLog(":memory:") as log:
        log.close()


def test_closed_log_still_refuses_work():
    log = EventLog(":memory:")
    log.close()
    with pytest.raises(EventLogError):
        log.append("t", "note", {})


def test_returned_event_is_not_aliased_to_the_callers_dict():
    with EventLog(":memory:") as log:
        data = {"a": 1}
        event = log.append("t", "note", data)
        data["a"] = 2
        assert event.data == {"a": 1}
        assert log.replay("t")[0].data == {"a": 1}


def test_mutating_a_returned_event_does_not_change_the_log():
    with EventLog(":memory:") as log:
        event = log.append("t", "note", {"a": [1]})
        event.data["a"].append(2)
        assert log.replay("t")[0].data == {"a": [1]}
