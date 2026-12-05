from cassini.conversations import ConversationStore


def test_conversation_outcomes_survive_reopen(tmp_path):
    path = tmp_path / "conversations.db"
    with ConversationStore(path) as store:
        conversation = store.create("orbit")
        first = store.start(conversation.id, "first")
        store.finish(conversation.id, first, reply="answer")
        failed = store.start(conversation.id, "failure")
        store.finish(conversation.id, failed)
        store.start(conversation.id, "interrupted")
        other = store.create(None)
    with ConversationStore(path) as store:
        assert store.conversations() == [conversation, other]
        turns = store.history(conversation.id)
        assert [(t.request, t.status, t.reply) for t in turns] == [
            ("first", "completed", "answer"),
            ("failure", "failed", None),
            ("interrupted", "incomplete", None),
        ]
        assert store.history(conversation.id, 1) == turns[-1:]
        assert store.history(other.id) == []
