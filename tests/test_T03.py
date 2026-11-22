import datetime as dt
import sqlite3

import pytest

from cassini.eventlog import EventLog, EventLogError


def make_clock():
    now = dt.datetime(2026, 11, 20, 17, 0, 0, tzinfo=dt.timezone.utc)

    def clock():
        nonlocal now
        now += dt.timedelta(seconds=1)
        return now

    return clock


@pytest.fixture
def log():
    with EventLog(":memory:", clock=make_clock()) as event_log:
        yield event_log


def test_append_returns_a_complete_event(log):
    event = log.append("task-a", "note", {"msg": "hi"})
    assert (event.id, event.task_id, event.seq, event.kind) == (1, "task-a", 1, "note")
    assert event.data == {"msg": "hi"}
    assert event.ts == "2026-11-20T17:00:01+00:00"


def test_default_clock_gives_utc_timestamps():
    with EventLog(":memory:") as event_log:
        event = event_log.append("t", "note", {})
    parsed = dt.datetime.fromisoformat(event.ts)
    assert parsed.utcoffset() == dt.timedelta(0)


def test_seq_counts_per_task_and_ids_are_global(log):
    first = log.append("a", "note", {})
    second = log.append("b", "note", {})
    third = log.append("a", "note", {})
    assert [e.seq for e in (first, second, third)] == [1, 1, 2]
    assert [e.id for e in (first, second, third)] == [1, 2, 3]


def test_replay_returns_events_in_order(log):
    appended = [log.append("a", "note", {"i": i}) for i in range(3)]
    log.append("b", "note", {})
    assert log.replay("a") == appended


def test_replay_of_unknown_task_is_empty(log):
    assert log.replay("nothing") == []


def test_tasks_are_listed_by_first_appearance(log):
    log.append("b", "note", {})
    log.append("a", "note", {})
    log.append("b", "note", {})
    assert log.tasks() == ["b", "a"]


def test_data_round_trips_exactly(log):
    data = {"a": [1, 2, {"b": None}], "t": "h\u00e9llo \u2713", "n": 1.5, "ok": True}
    log.append("t", "note", data)
    assert log.replay("t")[0].data == data


def test_log_persists_across_reopen(tmp_path):
    path = tmp_path / "events.db"
    with EventLog(path) as first:
        before = first.append("t", "note", {"k": 1})
    with EventLog(path) as second:
        assert second.replay("t") == [before]
        after = second.append("t", "note", {"k": 2})
    assert (after.seq, after.id) == (2, 2)


def test_database_refuses_update_and_delete(tmp_path):
    path = tmp_path / "events.db"
    with EventLog(path) as event_log:
        event_log.append("t", "note", {})
    con = sqlite3.connect(path)
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("UPDATE events SET kind = 'other'")
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("DELETE FROM events")
    con.close()


@pytest.mark.parametrize("kind", ["", "Bad", "two words", "1abc", "tool-call"])
def test_bad_kinds_are_rejected(log, kind):
    with pytest.raises(EventLogError):
        log.append("t", kind, {})


def test_good_kind_with_underscore_is_accepted(log):
    assert log.append("t", "tool_call", {}).kind == "tool_call"


def test_empty_task_id_is_rejected(log):
    with pytest.raises(EventLogError):
        log.append("", "note", {})


def test_data_must_be_a_dict(log):
    with pytest.raises(EventLogError):
        log.append("t", "note", [1, 2])


def test_unserializable_data_is_rejected_and_not_stored(log):
    with pytest.raises(EventLogError):
        log.append("t", "note", {"x": object()})
    assert log.replay("t") == []
    assert log.append("t", "note", {}).seq == 1


def test_closed_log_refuses_work():
    event_log = EventLog(":memory:")
    event_log.close()
    with pytest.raises(EventLogError):
        event_log.append("t", "note", {})
    with pytest.raises(EventLogError):
        event_log.replay("t")
