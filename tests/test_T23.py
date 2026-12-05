from cassini.brain import SqliteBrain
from cassini.runtime_memory import recall_context


def test_memory_context_is_project_scoped_and_budgeted():
    with SqliteBrain(":memory:") as brain:
        brain.remember("Use SQLite", project="orbit", pinned=True)
        brain.remember("Use something else", project="prism", pinned=True)
        assert recall_context(brain, "SQLite", "orbit", 1)[0] == ""
        text, elapsed = recall_context(brain, "SQLite", "orbit", 400)
        assert "Use SQLite" in text
        assert "something else" not in text
        assert elapsed >= 0
