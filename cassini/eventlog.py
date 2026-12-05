import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from types import TracebackType
from typing import Any

from cassini.contracts import Event


class EventLogError(ValueError):
    pass


def _event(row: tuple[Any, ...]) -> Event:
    return Event(*row[:5], json.loads(row[5]))


class EventLog:
    def __init__(
        self, path: str | Path, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._clock = clock if clock is not None else lambda: datetime.now(timezone.utc)
        self._db: sqlite3.Connection | None = sqlite3.connect(path)
        try:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    ts TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    data TEXT NOT NULL,
                    UNIQUE (task_id, seq)
                );
                CREATE TRIGGER IF NOT EXISTS events_no_update
                BEFORE UPDATE ON events BEGIN
                    SELECT RAISE(ABORT, 'events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS events_no_delete
                BEFORE DELETE ON events BEGIN
                    SELECT RAISE(ABORT, 'events are append-only');
                END;
            """)
        except sqlite3.Error:
            self.close()
            raise

    def _connection(self) -> sqlite3.Connection:
        if self._db is None:
            raise EventLogError("event log is closed")
        return self._db

    def append(self, task_id: str, kind: str, data: dict[str, Any]) -> Event:
        db = self._connection()
        if not isinstance(task_id, str) or not task_id:
            raise EventLogError("task_id must be a non-empty string")
        if not isinstance(kind, str) or not re.fullmatch(r"[a-z][a-z_]*", kind):
            raise EventLogError("invalid event kind")
        if not isinstance(data, dict):
            raise EventLogError("event data must be a dict")
        try:
            payload = json.dumps(data, allow_nan=False)
            stored_data = json.loads(payload)
        except (TypeError, ValueError, RecursionError) as exc:
            raise EventLogError("event data must be JSON-serializable") from exc
        ts = self._clock().isoformat()
        with db:
            [(event_id, seq)] = db.execute(
                """
                INSERT INTO events (task_id, seq, ts, kind, data)
                SELECT ?, COALESCE(MAX(seq), 0) + 1, ?, ?, ?
                FROM events WHERE task_id = ?
                RETURNING id, seq
                """,
                (task_id, ts, kind, payload, task_id),
            ).fetchall()
        return Event(event_id, task_id, seq, ts, kind, stored_data)

    def first(self, task_id: str) -> Event | None:
        row = self._connection().execute(
            "SELECT id, task_id, seq, ts, kind, data FROM events WHERE task_id = ? ORDER BY seq LIMIT 1",
            (task_id,),
        ).fetchone()
        return _event(row) if row else None

    def first_events(self) -> Iterator[Event]:
        with closing(self._connection().execute("""
            SELECT e.id, e.task_id, e.seq, e.ts, e.kind, e.data
            FROM (
                SELECT task_id, MIN(seq) AS seq, MIN(id) AS first_id
                FROM events GROUP BY task_id
            ) AS tasks JOIN events e USING (task_id, seq)
            ORDER BY tasks.first_id
        """)) as rows:
            for row in rows:
                yield _event(row)

    def replay(self, task_id: str, *, limit: int | None = None) -> list[Event]:
        db = self._connection()
        if limit is None:
            rows = db.execute(
                "SELECT id, task_id, seq, ts, kind, data FROM events WHERE task_id = ? ORDER BY seq",
                (task_id,),
            )
        else:
            rows = reversed(db.execute(
                "SELECT id, task_id, seq, ts, kind, data FROM events WHERE task_id = ?"
                " ORDER BY seq DESC LIMIT ?", (task_id, limit),
            ).fetchall())
        return [_event(row) for row in rows]

    def tasks(self) -> list[str]:
        rows = self._connection().execute("SELECT task_id FROM events GROUP BY task_id ORDER BY MIN(id)")
        return [task_id for (task_id,) in rows]

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def __enter__(self) -> "EventLog":
        self._connection()
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
