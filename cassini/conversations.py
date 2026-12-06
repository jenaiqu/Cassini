from pathlib import Path
from typing import Self
from uuid import uuid4

from cassini.contracts import Event
from cassini.eventlog import EventLog
from cassini.runtime_contracts import Conversation, RuntimeError, Turn

VERSION = 1


def _project(event: Event) -> str | None:
    if event.kind != "conversation" or event.data.get("version") != VERSION:
        raise RuntimeError("Unsupported conversation format.")
    return event.data["project"]


class ConversationStore:
    def __init__(self, path: str | Path) -> None:
        self._log = EventLog(path)

    def create(self, project: str | None) -> Conversation:
        conversation = Conversation(uuid4().hex, project)
        self._log.append(conversation.id, "conversation", {"version": VERSION, "project": project})
        return conversation

    def get(self, conversation_id: str) -> Conversation:
        event = self._log.first(conversation_id)
        if event is None:
            raise RuntimeError("Unknown conversation.")
        return Conversation(conversation_id, _project(event))

    def conversations(self) -> list[Conversation]:
        return [Conversation(event.task_id, _project(event)) for event in self._log.first_events()]

    def count(self) -> int:
        count = 0
        for header in self._log.first_events():
            _project(header)
            count += 1
        return count

    def start(self, conversation_id: str, request: str) -> int:
        self.get(conversation_id)
        return self._log.append(conversation_id, "request", {"text": request}).seq

    def finish(
        self, conversation_id: str, turn_id: int, *, reply: str | None = None,
        diagnostics: dict[str, int | float] | None = None,
    ) -> None:
        kind = "failed" if reply is None else "completed"
        self._log.append(conversation_id, kind, {"turn": turn_id, "reply": reply, "context": diagnostics})

    def history(self, conversation_id: str, limit: int = 20) -> list[Turn]:
        self.get(conversation_id)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise RuntimeError("History limit must be an integer from 1 to 100.")
        events = self._log.replay(conversation_id, limit=2 * limit)
        outcomes = {e.data["turn"]: e for e in events if e.kind in {"completed", "failed"}}
        turns = []
        for event in events:
            if event.kind == "request":
                outcome = outcomes.get(event.seq)
                turns.append(Turn(
                    event.seq, event.data["text"], outcome.kind if outcome else "incomplete",
                    outcome.data["reply"] if outcome else None,
                ))
        return turns[-limit:]

    def close(self) -> None:
        self._log.close()

    def __enter__(self) -> Self:
        self._log.__enter__()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
