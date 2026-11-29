"""T17: brain hardening. Each test pins a fault that was found by running the code."""
import threading
import time

import pytest

from cassini.brain import SqliteBrain
from cassini.brain_contracts import BLOCK_HEADER, BrainError
from cassini.brain_rules import MAX_QUERY_WORDS, query_words

# --- two brains on one file ---------------------------------------------------------

def test_two_brains_saying_the_same_thing_at_once_keep_one_memory(tmp_path):
    path = tmp_path / "brain.db"
    brains = [SqliteBrain(path), SqliteBrain(path)]
    errors = []

    def work(brain):
        try:
            for number in range(40):
                brain.remember(f"shared note {number}")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(brain,)) for brain in brains]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert brains[0].count() == 40
    for brain in brains:
        brain.close()


# --- opening a bad file or path -----------------------------------------------------

def test_a_missing_folder_is_a_brain_error(tmp_path):
    with pytest.raises(BrainError):
        SqliteBrain(tmp_path / "no" / "such" / "brain.db")


def test_a_file_that_is_not_a_database_is_a_brain_error(tmp_path):
    path = tmp_path / "junk.db"
    path.write_bytes(b"this is not a database at all" * 20)
    with pytest.raises(BrainError):
        SqliteBrain(path)
    assert path.read_bytes().startswith(b"this is not")  # and it was left alone


@pytest.mark.parametrize("bad", [None, "", 5, b"brain.db"])
def test_a_bad_path_is_refused_and_creates_nothing(bad, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(BrainError):
        SqliteBrain(bad)
    assert list(tmp_path.iterdir()) == []


# --- secrets in more places and more shapes -----------------------------------------

MORE_SECRETS = [
    '{"api_key": "abcd1234efgh5678"}',
    "aws_secret_access_key = wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    "client_secret: abcd1234efgh5678",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnopqrstuvwxyz",
    "postgres://user:hunter2hunter2@db.example.com/app",
]


@pytest.mark.parametrize("text", MORE_SECRETS)
def test_more_secret_shapes_are_refused(text):
    with SqliteBrain(":memory:") as brain:
        with pytest.raises(BrainError, match="secret"):
            brain.remember(text)
        assert brain.count() == 0


@pytest.mark.parametrize("field", ["source", "project", "tags"])
def test_a_secret_cannot_hide_in_another_field(field):
    key = "sk-abcdefghijklmnopqrstuvwx"
    kwargs = {field: [key] if field == "tags" else key}
    with SqliteBrain(":memory:") as brain:
        with pytest.raises(BrainError, match="secret"):
            brain.remember("an ordinary note", **kwargs)
        assert brain.count() == 0


def test_a_secret_cannot_arrive_through_update_tags():
    with SqliteBrain(":memory:") as brain:
        memory = brain.remember("an ordinary note")
        with pytest.raises(BrainError, match="secret"):
            brain.update(memory.id, tags=["sk-abcdefghijklmnopqrstuvwx"])
        assert brain.get(memory.id) == memory


@pytest.mark.parametrize("text", [
    "Secretary: Alexandria Johnson handles billing",
    "Checkpoint 6ba361a0123456789abcdef0123456789abcdef is the stable build",
    "The token limit is 1000 per request on the free plan",
    "Docs live at https://example.com:8080/guide/start",
    "Mail alice@example.com about the key rotation",
])
def test_ordinary_notes_are_still_fine(text):
    with SqliteBrain(":memory:") as brain:
        assert brain.remember(text).text == text


# --- a huge query stays cheap -------------------------------------------------------

def test_query_words_are_distinct_capped_and_in_order():
    words = query_words("limiter Limiter the rate " + " ".join(f"w{n}" for n in range(500)))
    assert words[:3] == ["limiter", "rate", "w0"]
    assert len(words) == MAX_QUERY_WORDS == 32
    assert len(set(words)) == len(words)


def test_a_pasted_essay_as_a_query_is_fast_and_still_finds_the_note():
    with SqliteBrain(":memory:") as brain:
        brain.remember("We chose a sliding window rate limiter")
        essay = "limiter " + " ".join(f"word{n}x" for n in range(100_000))
        started = time.perf_counter()
        hits = brain.recall(essay)
        block = brain.context_block(essay)
        assert time.perf_counter() - started < 5
    assert len(hits) == 1
    assert block.startswith(BLOCK_HEADER)


# --- one oversized pinned note must not block the others ----------------------------

def test_an_oversized_pinned_note_is_skipped_not_blocking():
    with SqliteBrain(":memory:") as brain:
        brain.remember("small standing rule", pinned=True)
        brain.remember("big " * 300, pinned=True)  # newer, far over half the budget
        block = brain.context_block("zebra", max_chars=1000)
    assert block == BLOCK_HEADER + "\n- (note) small standing rule"
