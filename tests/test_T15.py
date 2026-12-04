"""T15: the brain store. Remember, get, list, count, update, forget, input checks,
secret refusal, and a SQLite file that is safe to share."""
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest

from cassini.brain import SqliteBrain
from cassini.brain_contracts import MAX_TEXT, BrainError, Memory

T0 = "2026-11-28T12:00:00+00:00"
T1 = "2026-11-28T12:01:00+00:00"


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, seconds=1):
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def brain(clock):
    with SqliteBrain(":memory:", clock=clock) as brain:
        yield brain


# --- remember and get --------------------------------------------------------

def test_remember_returns_a_full_memory(brain):
    memory = brain.remember("Prefers short answers")
    assert memory == Memory(1, "note", "Prefers short answers", None, (), "user", False, T0, T0)
    assert brain.get(memory.id) == memory


def test_get_of_an_unknown_id_is_none(brain):
    assert brain.get(999) is None


def test_ids_are_never_reused(brain):
    first = brain.remember("one")
    assert brain.forget(first.id) is True
    assert brain.remember("two").id > first.id


def test_values_are_normalised(brain):
    memory = brain.remember(
        "  Chose SQLite  ", project=" Quasar ", tags=["SQLite", " FTS ", "sqlite"], source=" chat ",
    )
    assert (memory.text, memory.project, memory.tags, memory.source) == (
        "Chose SQLite", "quasar", ("sqlite", "fts"), "chat",
    )


def test_the_longest_allowed_text_is_accepted(brain):
    assert len(brain.remember("x" * MAX_TEXT).text) == MAX_TEXT


BAD_REMEMBER = [
    ("", {}), ("   ", {}), (None, {}), (123, {}), ("x" * (MAX_TEXT + 1), {}),
    ("ok", {"kind": "gossip"}),
    ("ok", {"project": ""}), ("ok", {"project": "   "}), ("ok", {"project": "p" * 61}),
    ("ok", {"tags": ["two words"]}), ("ok", {"tags": [""]}), ("ok", {"tags": ["t" * 41]}),
    ("ok", {"tags": "abc"}),
    ("ok", {"source": ""}), ("ok", {"source": "s" * 81}),
    ("ok", {"pinned": "yes"}),
]


@pytest.mark.parametrize("text, kwargs", BAD_REMEMBER)
def test_bad_input_is_refused(brain, text, kwargs):
    with pytest.raises(BrainError):
        brain.remember(text, **kwargs)
    assert brain.count() == 0


SECRETS = [
    "my key is sk-abcdefghijklmnopqrstuvwx",
    "gsk_abcdefghijklmnopqrstuv",
    "nvapi-abcdefghijklmnopqrstuvwxyz123456",
    "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
    "AKIAABCDEFGHIJKLMNOP",
    "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345",
    "-----BEGIN RSA PRIVATE KEY-----",
    "password = hunter2hunter2",
    "api_key: abcd1234efgh5678",
    "google key AIza" + "a" * 35,
    "hugging face token hf_" + "a" * 34,
    "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
]


@pytest.mark.parametrize("text", SECRETS)
def test_secrets_are_refused(brain, text):
    with pytest.raises(BrainError, match="secret"):
        brain.remember(text)
    assert brain.count() == 0


@pytest.mark.parametrize("text", [
    "Prefers task-based planning",
    "Ask-first approvals for risky tools",
    "The risk-aware gateway skips paid providers",
    "Keys live in the env var named GROQ_API_KEY, never in notes",
    "Google API keys start with AIza and Hugging Face tokens with hf_",
])
def test_ordinary_notes_about_keys_are_fine(brain, text):
    assert brain.remember(text).text == text


# --- saying the same thing twice ---------------------------------------------------

def test_the_same_thing_twice_keeps_one_memory(brain, clock):
    first = brain.remember(
        "Chose a sliding window limiter", kind="decision", project="Quasar", tags=["limiter"],
    )
    clock.advance(60)
    again = brain.remember(
        "  chose a SLIDING   window limiter ", kind="decision", project="quasar",
        tags=["gateway", "limiter"], pinned=True,
    )
    assert again.id == first.id
    assert again.text == first.text
    assert again.tags == ("limiter", "gateway")
    assert again.pinned is True
    assert (again.created, again.updated) == (first.created, T1)
    assert brain.count() == 1
    later = brain.remember("chose a sliding window limiter", kind="decision", project="quasar")
    assert later.pinned is True


def test_the_same_words_in_another_kind_or_project_are_separate(brain):
    ids = {
        brain.remember("Uses SQLite").id,
        brain.remember("Uses SQLite", kind="fact").id,
        brain.remember("Uses SQLite", project="quasar").id,
    }
    assert len(ids) == 3


# --- update ---------------------------------------------------------------------

def test_update_changes_only_what_is_asked(brain, clock):
    memory = brain.remember("Old wording", kind="fact", project="quasar", tags=["a"], source="chat")
    clock.advance(60)
    changed = brain.update(memory.id, text="New wording", tags=["B"], pinned=True)
    assert changed == Memory(
        memory.id, "fact", "New wording", "quasar", ("b",), "chat", True, memory.created, T1,
    )
    assert brain.get(memory.id) == changed


def test_update_can_change_one_field(brain):
    memory = brain.remember("Keep this wording", tags=["a"])
    pinned = brain.update(memory.id, pinned=True)
    assert (pinned.text, pinned.tags, pinned.pinned) == ("Keep this wording", ("a",), True)


@pytest.mark.parametrize("kwargs", [
    {}, {"text": ""}, {"text": "x" * (MAX_TEXT + 1)},
    {"text": "the key is sk-abcdefghijklmnopqrstuvwx"},
    {"tags": ["bad tag"]}, {"pinned": "yes"},
])
def test_bad_updates_are_refused_and_change_nothing(brain, kwargs):
    memory = brain.remember("Original")
    with pytest.raises(BrainError):
        brain.update(memory.id, **kwargs)
    assert brain.get(memory.id) == memory


def test_updating_an_unknown_memory_is_an_error(brain):
    with pytest.raises(BrainError):
        brain.update(999, text="nope")


def test_update_cannot_copy_another_memory(brain):
    first = brain.remember("Chose SQLite")
    second = brain.remember("Chose Postgres")
    with pytest.raises(BrainError):
        brain.update(second.id, text="  chose sqlite ")
    assert brain.get(second.id).text == "Chose Postgres"
    assert first.id != second.id


def test_update_may_reword_a_memory_to_itself_in_another_case(brain):
    memory = brain.remember("shouting")
    assert brain.update(memory.id, text="SHOUTING").text == "SHOUTING"


# --- forget -------------------------------------------------------------------------

def test_forget_deletes_for_good(brain):
    memory = brain.remember("Temporary")
    assert brain.forget(memory.id) is True
    assert brain.get(memory.id) is None
    assert brain.count() == 0
    assert brain.forget(memory.id) is False


@pytest.mark.parametrize("bad", [0, -1, "1", 1.5, True])
def test_ids_must_be_positive_integers(brain, bad):
    for call in (brain.get, brain.forget):
        with pytest.raises(BrainError):
            call(bad)
    with pytest.raises(BrainError):
        brain.update(bad, text="x")


# --- list and count -------------------------------------------------------------------

@pytest.fixture
def seeded(brain, clock):
    rows = {}
    plan = [
        ("a", {}),
        ("b", {"project": "quasar", "kind": "decision"}),
        ("c", {"project": "other"}),
        ("d", {"project": "quasar", "kind": "fact"}),
    ]
    for name, kwargs in plan:
        clock.advance(1)
        rows[name] = brain.remember(f"note {name}", **kwargs)
    return brain, rows


def ids(memories):
    return [memory.id for memory in memories]


def test_list_is_newest_first(seeded):
    brain, rows = seeded
    expected = [rows[k].id for k in "dcba"]
    assert ids(brain.list_memories()) == expected


def test_list_scopes_to_a_project_plus_global(seeded):
    brain, rows = seeded
    assert ids(brain.list_memories(project="Quasar")) == [rows[k].id for k in "dba"]
    assert ids(brain.list_memories(project="other")) == [rows[k].id for k in "ca"]


def test_list_filters_by_kind(seeded):
    brain, rows = seeded
    assert ids(brain.list_memories(kind="decision")) == [rows["b"].id]


def test_list_pages(seeded):
    brain, rows = seeded
    assert ids(brain.list_memories(limit=2)) == [rows["d"].id, rows["c"].id]
    assert ids(brain.list_memories(limit=2, offset=2)) == [rows["b"].id, rows["a"].id]


def test_updating_moves_a_memory_to_the_top(seeded, clock):
    brain, rows = seeded
    clock.advance(1)
    brain.update(rows["a"].id, pinned=True)
    assert brain.list_memories()[0].id == rows["a"].id


@pytest.mark.parametrize("kwargs", [
    {"limit": 0}, {"limit": 501}, {"limit": "5"}, {"offset": -1},
    {"kind": "gossip"}, {"project": ""},
])
def test_bad_list_arguments_are_refused(brain, kwargs):
    with pytest.raises(BrainError):
        brain.list_memories(**kwargs)


def test_count_follows_the_same_scope_rule(seeded):
    brain, _ = seeded
    assert brain.count() == 4
    assert brain.count(project="quasar") == 3
    assert brain.count(project="other") == 2


# --- the SQLite file -------------------------------------------------------------------

def test_memories_survive_reopening(tmp_path):
    path = tmp_path / "brain.db"
    with SqliteBrain(path) as brain:
        memory = brain.remember("Remember me", kind="fact", tags=["x"])
    with SqliteBrain(path) as brain:
        assert brain.get(memory.id) == memory


def test_the_file_uses_wal_and_a_schema_version(tmp_path):
    path = tmp_path / "brain.db"
    SqliteBrain(path).close()
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert db.execute("PRAGMA user_version").fetchone()[0] == 1
    db.close()


def test_a_newer_brain_file_is_refused(tmp_path):
    path = tmp_path / "brain.db"
    SqliteBrain(path).close()
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(BrainError):
        SqliteBrain(path)
    path.unlink()


def test_a_closed_brain_refuses_work_and_closing_twice_is_fine(clock):
    brain = SqliteBrain(":memory:", clock=clock)
    brain.close()
    brain.close()
    for call in (lambda: brain.get(1), lambda: brain.remember("x"), lambda: brain.count()):
        with pytest.raises(BrainError, match="closed"):
            call()


def test_leaving_the_with_block_closes_the_brain():
    with SqliteBrain(":memory:") as brain:
        pass
    with pytest.raises(BrainError):
        brain.count()


def test_threads_can_share_one_brain(tmp_path):
    brain = SqliteBrain(tmp_path / "brain.db")
    errors = []

    def work(worker):
        try:
            for number in range(25):
                brain.remember(f"note {worker}-{number}")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert brain.count() == 100
    brain.close()


def test_two_brains_can_share_one_file(tmp_path):
    path = tmp_path / "brain.db"
    first, second = SqliteBrain(path), SqliteBrain(path)
    for number in range(10):
        first.remember(f"first {number}")
        second.remember(f"second {number}")
    assert first.count() == 20
    first.close()
    second.close()
