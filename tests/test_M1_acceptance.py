"""M1 acceptance: a small working life for the second brain, across a restart."""
from cassini.brain import SqliteBrain
from cassini.brain_contracts import BLOCK_HEADER


def test_a_small_working_life(tmp_path):
    path = tmp_path / "brain.db"
    with SqliteBrain(path) as brain:
        brain.remember(
            "Wants Quasar to work with cloud and local models", kind="preference", pinned=True,
        )
        brain.remember(
            "Chose SQLite full text search for recall", kind="decision", project="quasar",
            tags=["brain"],
        )
        brain.remember("Groq free tier rejects 1000 token requests", kind="lesson", project="gateway")
        brain.remember("Likes oat milk", kind="fact")

    with SqliteBrain(path) as brain:  # a restart changes nothing
        block = brain.context_block(
            "what did we decide about recall search", project="quasar", max_chars=400
        )
        assert block.startswith(BLOCK_HEADER)
        assert "cloud and local models" in block   # pinned, always included
        assert "SQLite full text search" in block   # relevant to the query
        assert "Groq" not in block                  # belongs to another project
        assert "oat milk" not in block              # not relevant
        assert len(block) <= 400

        hit = brain.recall("groq token limit")[0]
        assert hit.memory.kind == "lesson"
        assert brain.forget(hit.memory.id) is True
        assert brain.recall("groq") == []
        assert brain.count() == 3
