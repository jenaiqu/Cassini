"""Exercise the actual local-owner CLI boundary on a new private terminal."""
import os
import re
import select
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX controlling-terminal and scratch gate")
ROOT = Path(__file__).resolve().parents[1]


def test_private_terminal_displays_exact_action_and_rejects_piped_approval(tmp_path):
    import pty

    with Quasar(tmp_path) as rt:
        job = rt.operations.propose(uuid4().hex, "scratch.create_note", {"text":"owner fixture\nsecond line"},
                                    project="atlas")["id"]
    cmd = [sys.executable, "-m", "cassini", "--data-dir", str(tmp_path), "--config", str(tmp_path/"absent"),
           "ops", "--project", "atlas", "approve", job]
    denied = subprocess.run(cmd, input=b"approved\n", capture_output=True, start_new_session=True, cwd=ROOT)
    assert denied.returncode == 1 and b"controlling terminal" in denied.stderr
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(ROOT)
        os.execv(cmd[0], cmd)
    try:
        transcript = b""
        deadline = time.monotonic() + 10
        while b"(anything else rejects)" not in transcript and time.monotonic() < deadline:
            if select.select([fd], [], [], 0.25)[0]:
                transcript += os.read(fd, 4096)
        assert b"owner fixture\\nsecond line" in transcript and b'"project": "atlas"' in transcript
        token = re.search(rb"typing ([a-f0-9]{12}) ", transcript)
        assert token
        os.write(fd, token.group(1)+b"\n")
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0
    finally:
        os.close(fd)
    with Quasar(tmp_path) as rt:
        assert rt.operations.run(job, project="atlas")["state"] == "completed"
        with rt.operations.store.transaction(False) as db:
            assert db.execute("SELECT text FROM op_note").fetchone()[0] == "owner fixture\nsecond line"


def test_copy_invalidates_unused_scratch_grant(tmp_path, monkeypatch):
    monkeypatch.setattr("cassini.operations.owner_consent", lambda _: True)
    src, dest = tmp_path/"source", tmp_path/"copy"
    with Quasar(src) as rt:
        job = rt.operations.propose(uuid4().hex,"scratch.create_note",{"text":"restore fixture"})["id"]
        rt.operations.approve(job)
    dest.mkdir(mode=0o700)
    target = dest/"conversations.db"
    target.touch(mode=0o600)
    with sqlite3.connect(src/target.name) as a, sqlite3.connect(target) as b:
        a.backup(b)
    from cassini.op_contracts import OperationError
    with Quasar(dest) as rt:
        with pytest.raises(OperationError, match="binding"):
            rt.operations.run(job)
        assert rt.operations.stop(job)["state"]=="cancelled"
