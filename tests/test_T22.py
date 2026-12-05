import pytest

from cassini.runtime_context import SYSTEM, capacity, prepare
from cassini.runtime_contracts import Interaction, RuntimeError, Turn


def test_mandatory_messages_are_preserved_and_limits_are_explicit():
    turn = Interaction("x" * 100, "chat", max_tokens=10)
    with pytest.raises(RuntimeError, match="capacity"):
        capacity(turn, (10, 20))
    cap = capacity(turn, (10, 100, 200))
    history = [Turn(1, "old " * 300, "completed", "old"),
               Turn(2, "recent", "completed", "answer")]
    request, stats = prepare(turn, history, cap)
    assert [m.content for m in request.messages] == [SYSTEM, "recent", "answer", turn.text]
    assert request.max_tokens == 10
    assert stats.estimated_tokens <= cap
    assert stats.history_turns == 1
