import os
import stat

import pytest

from cassini.runtime import Quasar

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX permission mode assertions")


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.parametrize("mask", [0o000, 0o022])
def test_new_data_tree_and_sqlite_sidecars_are_private(tmp_path, mask):
    directory = tmp_path / "new" / "data"
    previous = os.umask(mask)
    try:
        with Quasar(directory) as runtime:
            assert mode(directory.parent) == mode(directory) == 0o700
            databases = ["brain.db", "conversations.db", "usage.db"]
            for name in databases:
                assert mode(directory / name) == 0o600
            for name in ("brain.db", "usage.db"):
                assert mode(directory / (name + "-wal")) == 0o600
                assert mode(directory / (name + "-shm")) == 0o600
            conversation = runtime._store.create(None)
            db = runtime._store._log._connection()
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    "INSERT INTO events (task_id, seq, ts, kind, data) VALUES (?, 2, '', 'request', '{}')",
                    (conversation.id,),
                )
                assert mode(directory / "conversations.db-journal") == 0o600
            finally:
                db.rollback()
    finally:
        os.umask(previous)


def test_existing_modes_and_data_are_preserved_on_reopen(tmp_path):
    path = tmp_path / "data"
    with Quasar(path) as runtime:
        memory = runtime.memory.remember("Keep this test record.")
    path.chmod(0o755)
    (path / "brain.db").chmod(0o644)
    with Quasar(path) as runtime:
        assert runtime.memory.get(memory.id) == memory
        assert mode(path) == 0o755
        assert mode(path / "brain.db") == 0o644
