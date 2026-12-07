"""Native Windows checks using disposable data and a registry key outside Run."""
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from cassini import windows_startup
from cassini.runtime import Quasar
from cassini.windows_storage import effective_open, private_path
from test_windows_recovery_drill import STORES, restore, snapshot

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Requires native Windows APIs")
READ, WRITE, DELETE, CHANGE_DACL, CHANGE_OWNER = 0x80000000, 0x40000000, 0x10000, 0x40000, 0x80000


def test_native_registry_readback_on_disposable_key(tmp_path):
    key = f"Software\\QuasarAcceptance-{uuid4().hex}"
    data = Path(tmp_path.anchor) / "Quasar Acceptance"
    name, command = windows_startup.registration(data, data / "config.toml")
    with windows_startup.registry() as reg:
        assert windows_startup.state(reg, name, command, key_path=key) == "absent"
        try:
            windows_startup.change(reg, name, command, "registered", key_path=key)
            assert windows_startup.state(reg, name, command, key_path=key) == "registered"
            assert windows_startup.state(reg, name, "different command", key_path=key) == "conflict"
            windows_startup.change(reg, name, command, "absent", key_path=key)
            assert windows_startup.state(reg, name, command, key_path=key) == "absent"
        finally:
            try:
                reg.DeleteKey(reg.HKEY_CURRENT_USER, key)
            except FileNotFoundError:
                pass


def test_native_sqlite_writer_death_releases_lock_and_rolls_back(tmp_path):
    database = tmp_path / "disposable.db"
    marker = tmp_path / "ready"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE fixture(value INTEGER)")
    script = """import sqlite3, sys, time
from pathlib import Path
db = sqlite3.connect(sys.argv[1])
db.execute('BEGIN IMMEDIATE')
db.execute('INSERT INTO fixture VALUES(42)')
Path(sys.argv[2]).touch()
time.sleep(60)
"""
    with subprocess.Popen([sys.executable, "-I", "-c", script, str(database), str(marker)]) as process:
        from time import monotonic, sleep

        try:
            deadline = monotonic() + 10
            while not marker.exists() and process.poll() is None and monotonic() < deadline:
                sleep(0.02)
            assert marker.exists()
            with closing(sqlite3.connect(database, timeout=0)) as db:
                with pytest.raises(sqlite3.OperationalError) as failure:
                    db.execute("BEGIN IMMEDIATE")
                assert failure.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        finally:
            process.kill()
            process.wait(timeout=10)
    with closing(sqlite3.connect(database, timeout=0)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert db.execute("SELECT * FROM fixture").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def test_native_private_restore_and_live_sidecars():
    root = os.environ.get("QUASAR_WINDOWS_DISPOSABLE_ROOT")
    owner = os.environ.get("QUASAR_WINDOWS_OWNER_SID")
    if not root or not owner:
        pytest.skip("Provide a pre-provisioned disposable Windows root and its owner SID")
    parent = Path(root)
    assert parent.is_absolute() and private_path(parent, owner, directory=True)
    with TemporaryDirectory(dir=parent) as scratch:
        base = Path(scratch)
        source, backup, restored = (base / name for name in ("source", "backup", "restored"))
        with Quasar(source):
            pass
        manifest = snapshot(source, backup)
        with pytest.raises(InterruptedError):
            restore(backup, restored, manifest, interrupt=True)
        assert set(base.iterdir()) == {source, backup}
        restore(backup, restored, manifest)
        for directory in (source, backup, restored):
            for name in STORES:
                path = directory / name
                assert private_path(path, owner)
                assert effective_open(path, READ) and effective_open(path, WRITE)
        database = restored / STORES[0]
        with closing(sqlite3.connect(database)) as db:
            assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
            db.execute("CREATE TABLE disposable_probe(value INTEGER)")
            db.commit()
            for suffix in ("-wal", "-shm"):
                sidecar = database.with_name(database.name + suffix)
                assert private_path(sidecar, owner) and effective_open(sidecar, READ)


def test_native_unrelated_identity_is_denied():
    value = os.environ.get("QUASAR_WINDOWS_DENIED_FIXTURE")
    if not value:
        pytest.skip("Run under an unrelated unprivileged identity with a disposable owner fixture path")
    path = Path(value)
    assert path.is_absolute()
    for rights in (READ, WRITE, DELETE, CHANGE_DACL, CHANGE_OWNER):
        assert not effective_open(path, rights)
