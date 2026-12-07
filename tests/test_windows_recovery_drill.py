"""Coordinated restore acceptance against disposable databases and existing authority."""
import hashlib
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from cassini.background import Background
from cassini.mission_records import checkpoint, inspect
from cassini.mission_work import generate
from cassini.op_contracts import OperationError
from cassini.runtime import Quasar

STORES = ("conversations.db", "brain.db", "usage.db")


def snapshot(source, backup):
    backup.mkdir(mode=0o700)
    manifest = {}
    for name in STORES:
        target = backup / name
        target.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect((source / name).as_uri() + "?mode=ro", uri=True)) as db:
            with closing(sqlite3.connect(target)) as copy:
                db.backup(copy)
        manifest[name] = hashlib.sha256(target.read_bytes()).digest()
    return manifest


def restore(backup, destination, manifest, *, interrupt=False):
    """Publish only a complete, verified disposable copy."""
    with TemporaryDirectory(dir=destination.parent) as scratch:
        work = Path(scratch) / "candidate"
        work.mkdir(mode=0o700)
        for name in STORES:
            target = work / name
            target.touch(mode=0o600, exist_ok=False)
            shutil.copyfile(backup / name, target)
            if interrupt:
                raise InterruptedError("fixture interruption during restore")
            if hashlib.sha256(target.read_bytes()).digest() != manifest[name]:
                raise ValueError("Backup checksum does not match")
            with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as db:
                assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        work.rename(destination)


def test_disposable_backup_corruption_and_interruption_leave_source_intact(tmp_path):
    source, backup, destination = (tmp_path / name for name in ("source", "backup", "restored"))
    with Quasar(source):
        pass
    original = {name: (source / name).read_bytes() for name in STORES}
    manifest = snapshot(source, backup)
    with pytest.raises(InterruptedError):
        restore(backup, destination, manifest, interrupt=True)
    assert not destination.exists()
    with (backup / STORES[-1]).open("ab") as corrupt:
        corrupt.write(b"fixture corruption")
    with pytest.raises(ValueError, match="checksum"):
        restore(backup, destination, manifest)
    assert not destination.exists()
    assert set(tmp_path.iterdir()) == {source, backup}
    assert {name: (source / name).read_bytes() for name in STORES} == original
    clean = tmp_path / "verified-backup"
    clean_manifest = snapshot(source, clean)
    restore(clean, destination, clean_manifest)
    with Quasar(destination):
        pass


@pytest.mark.skipif(os.name != "posix", reason="Standing grants require the existing POSIX privacy gate")
def test_isolated_restore_retains_history_and_requires_fresh_standing_grant(tmp_path, monkeypatch):
    monkeypatch.setattr("cassini.missions.confirm_terminal", lambda *_: True)
    monkeypatch.setattr("cassini.background.resource_ready", lambda _: True)
    source, backup, restored = (tmp_path / name for name in ("source", "backup", "restored"))
    with Quasar(source) as runtime:
        bg = Background(runtime.operations)
        scope = [{"cap": "math.multiply", "args": {"a": 6, "b": 7}}]
        mission = bg.missions.create("atlas", "Restore exercise", "Verify durable state", scope)["id"]
        grant = bg.missions.authorize("atlas", mission)["id"]
        objective = generate(bg.missions, "atlas", mission, grant, uuid4().hex)["id"]
        child = next(row["id"] for row in inspect(bg.missions, "atlas", mission, "progress")
                     if row["parent"] == objective)
        bg.enqueue("atlas", mission, grant, child)
        receipt = bg.tick(bg.start())
        saved = checkpoint(bg.missions, "atlas", mission)
        history = inspect(bg.missions, "atlas", mission, "restore", saved)
        audit = inspect(bg.missions, "atlas", mission, "audit")
        evidence = runtime.knowledge.store.create("claim", "Synthetic observation", project="atlas")
    manifest = snapshot(source, backup)
    restore(backup, restored, manifest)

    with Quasar(restored) as runtime:
        bg = Background(runtime.operations)
        assert inspect(bg.missions, "atlas", mission, "restore", saved) == history
        assert inspect(bg.missions, "atlas", mission, "audit") == audit
        assert runtime.operations.inspect(receipt["id"], project="atlas")["state"] == "completed"
        assert runtime.knowledge.store.get(evidence.id, project="atlas") == evidence
        with pytest.raises(OperationError, match="another storage instance"):
            bg.enqueue("atlas", mission, grant, child)
        assert [row["id"] for row in runtime.operations.records(project="atlas")] == [receipt["id"]]
    for directory in (backup, restored):
        assert directory.stat().st_mode & 0o077 == 0
        assert all((directory / name).stat().st_mode & 0o077 == 0 for name in STORES)
