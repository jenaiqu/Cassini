import pytest

from cassini.runtime import Quasar
from cassini.runtime_contracts import RuntimeError


@pytest.mark.parametrize("count", [0, 1, 100])
def test_status_counts_all_conversation_states_in_one_query(tmp_path, count):
    with Quasar(tmp_path) as runtime:
        for index in range(count):
            conv = runtime._store.create("atlas")
            if index % 4 != 0:
                turn = runtime._store.start(conv.id, "Synthetic request")
                if index % 4 == 1:
                    runtime._store.finish(conv.id, turn, reply="Synthetic reply")
                elif index % 4 == 2:
                    runtime._store.finish(conv.id, turn)
    with Quasar(tmp_path) as runtime:
        sql = []
        connection = runtime._store._log._connection()
        connection.set_trace_callback(sql.append)
        try:
            assert runtime.status()["conversations"] == count
        finally:
            connection.set_trace_callback(None)
        assert len(sql) == 1


@pytest.mark.parametrize(("payload", "expected"), [
    ({"version": 2, "project": None}, RuntimeError),
    ({"version": 1}, KeyError),
])
def test_status_retains_existing_header_validation(tmp_path, payload, expected):
    with Quasar(tmp_path) as runtime:
        runtime._store._log.append("old", "conversation", payload)
        with pytest.raises(expected) as listed:
            runtime.conversations()
        with pytest.raises(expected) as counted:
            runtime.status()
        assert str(counted.value) == str(listed.value)
