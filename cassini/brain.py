"""SQLite-backed memory storage, recall, and context rendering."""
from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

from cassini.brain_contracts import (
    BLOCK_HEADER, DEFAULT_RECALL_LIMIT, MAX_LIST_LIMIT, MAX_RECALL_LIMIT, BrainError, Hit, Memory,
)
from cassini.brain_rules import (
    clean_id, clean_kind, clean_limit, clean_pinned, clean_project, clean_source, clean_tags,
    clean_text, is_int, norm, query_words, refuse_secrets,
)

SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL, text TEXT NOT NULL, norm TEXT NOT NULL,
    project TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL, updated TEXT NOT NULL,
    UNIQUE(kind, project, norm));
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
    text, tags, content='memories', content_rowid='id', tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memory_fts(rowid, text, tags) VALUES (new.id, new.text, new.tags); END;
CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memory_fts(memory_fts, rowid, text, tags)
    VALUES ('delete', old.id, old.text, old.tags); END;
CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
    INSERT INTO memory_fts(memory_fts, rowid, text, tags)
    VALUES ('delete', old.id, old.text, old.tags);
    INSERT INTO memory_fts(rowid, text, tags) VALUES (new.id, new.text, new.tags); END;
"""
_COLUMNS = "id, kind, text, project, tags, source, pinned, created, updated"


def _scope(project: str | None, column: str = "project") -> tuple[str, list[str]]:
    """SQL for the scope rule: None means everything, a project means it plus global."""
    if project is None:
        return "1", []
    return f"({column} = ? OR {column} = '')", [project]


class SqliteBrain:
    def __init__(
        self, path: str | Path, clock: Callable[[], datetime] | None = None
    ) -> None:
        if not isinstance(path, (str, Path)) or not str(path):
            raise BrainError("path must be a file path or ':memory:'")
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.RLock()
        self._db: sqlite3.Connection | None = None
        try:
            self._db = sqlite3.connect(
                str(path), timeout=5, check_same_thread=False, isolation_level=None
            )
            self._setup()
        except BaseException as exc:
            if self._db is not None:
                self._db.close()
                self._db = None
            if isinstance(exc, sqlite3.Error):
                raise BrainError(f"cannot open the brain: {exc}") from exc
            raise

    def _setup(self) -> None:
        db = self._conn()
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise BrainError(f"brain file is version {version}, newer than {SCHEMA_VERSION}")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA secure_delete=ON")
            db.executescript(_SCHEMA)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        except sqlite3.OperationalError as exc:
            if "fts5" in str(exc).lower():
                raise BrainError("SQLite FTS5 is not available") from exc
            raise

    def _conn(self) -> sqlite3.Connection:
        if self._db is None:
            raise BrainError("the brain is closed")
        return self._db

    def _now(self) -> str:
        return self._clock().astimezone(UTC).isoformat()

    def _write(self, work: Callable[[sqlite3.Connection], object]) -> object:
        """Run `work` in one write transaction. IMMEDIATE takes the write lock up front, so
        a second brain on the same file waits its turn instead of failing half way."""
        with self._lock:
            db = self._conn()
            db.execute("BEGIN IMMEDIATE")
            try:
                result = work(db)
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            return result

    @staticmethod
    def _row(row: tuple) -> Memory:
        id_, kind, text, project, tags, source, pinned, created, updated = row
        return Memory(id_, kind, text, project or None, tuple(tags.split()), source,
                      bool(pinned), created, updated)

    def _fetch(self, db: sqlite3.Connection, memory_id: int) -> Memory | None:
        row = db.execute(f"SELECT {_COLUMNS} FROM memories WHERE id = ?", (memory_id,)).fetchone()
        return self._row(row) if row else None

    def remember(
        self, text: str, *, kind: str = "note", project: str | None = None,
        tags: Sequence[str] = (), source: str = "user", pinned: bool = False,
    ) -> Memory:
        text, kind, project = clean_text(text), clean_kind(kind), clean_project(project)
        tags, source, pinned = clean_tags(tags), clean_source(source), clean_pinned(pinned)
        refuse_secrets(source, project or "", *tags)
        key = (kind, project or "", norm(text))

        def work(db: sqlite3.Connection) -> Memory:
            now = self._now()
            row = db.execute(
                f"SELECT {_COLUMNS} FROM memories WHERE kind = ? AND project = ? AND norm = ?", key
            ).fetchone()
            if row is None:
                cursor = db.execute(
                    "INSERT INTO memories(kind, text, norm, project, tags, source, pinned,"
                    " created, updated) VALUES (?,?,?,?,?,?,?,?,?)",
                    (kind, text, key[2], key[1], " ".join(tags), source, int(pinned), now, now),
                )
                return self._fetch(db, cursor.lastrowid)  # type: ignore[arg-type,return-value]
            old = self._row(row)
            merged = old.tags + tuple(tag for tag in tags if tag not in old.tags)
            db.execute(
                "UPDATE memories SET tags = ?, pinned = ?, updated = ? WHERE id = ?",
                (" ".join(merged), int(old.pinned or pinned), now, old.id),
            )
            return self._fetch(db, old.id)  # type: ignore[return-value]

        return self._write(work)  # type: ignore[return-value]

    def get(self, memory_id: int) -> Memory | None:
        memory_id = clean_id(memory_id)
        with self._lock:
            return self._fetch(self._conn(), memory_id)

    def update(
        self, memory_id: int, *, text: str | None = None,
        tags: Sequence[str] | None = None, pinned: bool | None = None,
    ) -> Memory:
        memory_id = clean_id(memory_id)
        if text is None and tags is None and pinned is None:
            raise BrainError("update needs text, tags or pinned")
        new_text = None if text is None else clean_text(text)
        new_tags = None if tags is None else clean_tags(tags)
        refuse_secrets(*(new_tags or ()))
        new_pinned = None if pinned is None else clean_pinned(pinned)

        def work(db: sqlite3.Connection) -> Memory:
            old = self._fetch(db, memory_id)
            if old is None:
                raise BrainError(f"no memory with id {memory_id}")
            fields = {"updated": self._now()}
            if new_text is not None:
                clash = db.execute(
                    "SELECT 1 FROM memories WHERE kind = ? AND project = ? AND norm = ?"
                    " AND id != ?", (old.kind, old.project or "", norm(new_text), memory_id),
                ).fetchone()
                if clash:
                    raise BrainError("another memory already says this")
                fields.update(text=new_text, norm=norm(new_text))
            if new_tags is not None:
                fields["tags"] = " ".join(new_tags)
            if new_pinned is not None:
                fields["pinned"] = int(new_pinned)
            sets = ", ".join(f"{name} = ?" for name in fields)
            db.execute(f"UPDATE memories SET {sets} WHERE id = ?", (*fields.values(), memory_id))
            return self._fetch(db, memory_id)  # type: ignore[return-value]

        return self._write(work)  # type: ignore[return-value]

    def forget(self, memory_id: int) -> bool:
        memory_id = clean_id(memory_id)
        return self._write(
            lambda db: db.execute("DELETE FROM memories WHERE id = ?", (memory_id,)).rowcount > 0
        )  # type: ignore[return-value]

    def list_memories(
        self, *, project: str | None = None, kind: str | None = None,
        limit: int = 50, offset: int = 0,
    ) -> list[Memory]:
        project = clean_project(project)
        if kind is not None:
            kind = clean_kind(kind)
        limit = clean_limit(limit, MAX_LIST_LIMIT)
        if not is_int(offset) or offset < 0:
            raise BrainError("offset must be 0 or more")
        where, args = _scope(project)
        if kind is not None:
            where, args = f"{where} AND kind = ?", [*args, kind]
        with self._lock:
            rows = self._conn().execute(
                f"SELECT {_COLUMNS} FROM memories WHERE {where}"
                " ORDER BY updated DESC, id DESC LIMIT ? OFFSET ?", (*args, limit, offset),
            ).fetchall()
        return [self._row(row) for row in rows]

    def count(self, *, project: str | None = None) -> int:
        where, args = _scope(clean_project(project))
        with self._lock:
            return self._conn().execute(
                f"SELECT COUNT(*) FROM memories WHERE {where}", args
            ).fetchone()[0]

    def recall(
        self, query: str, *, project: str | None = None,
        kinds: Sequence[str] | None = None, limit: int = DEFAULT_RECALL_LIMIT,
    ) -> list[Hit]:
        limit = clean_limit(limit, MAX_RECALL_LIMIT)
        if not isinstance(query, str):
            raise BrainError("query must be a string")
        project = clean_project(project)
        if kinds is not None and (isinstance(kinds, str) or not isinstance(kinds, Sequence)):
            raise BrainError("kinds must be a list")
        wanted = [clean_kind(kind) for kind in kinds or ()]
        words = query_words(query)
        match = " OR ".join(f'"{word}"' for word in words)
        where, args = _scope(project, "m.project")
        if wanted:
            where += f" AND m.kind IN ({','.join('?' * len(wanted))})"
            args += wanted
        sql = (
            "SELECT m.id, m.kind, m.text, m.project, m.tags, m.source, m.pinned, m.created,"
            " m.updated, bm25(memory_fts) AS rank FROM memory_fts"
            " JOIN memories m ON m.id = memory_fts.rowid"
            f" WHERE memory_fts MATCH ? AND {where}"
            " ORDER BY rank, m.updated DESC, m.id DESC LIMIT ?"
        )
        with self._lock:
            db = self._conn()
            rows = db.execute(sql, (match, *args, limit)).fetchall() if words else []
        return [Hit(self._row(row[:9]), -row[9]) for row in rows]

    def context_block(
        self, query: str, *, project: str | None = None, max_chars: int = 2000
    ) -> str:
        if not is_int(max_chars) or max_chars < 1:
            raise BrainError("max_chars must be 1 or more")
        project = clean_project(project)
        lines: list[str] = []
        seen: set[int] = set()
        used, pin_limit = len(BLOCK_HEADER), max_chars // 2

        def add(id_: int, kind: str, text: str, project: str | None, limit: int) -> None:
            nonlocal used
            label = f"{kind}, {' '.join(project.split())}" if project else kind
            line = f"- ({label}) {' '.join(text.split())}"
            length = used + len(line) + 1
            if id_ not in seen and length <= limit:
                lines.append(line)
                seen.add(id_)
                used = length

        where, args = _scope(project)
        with self._lock, closing(self._conn().execute(
            f"SELECT id, kind, text, project FROM memories WHERE pinned = 1 AND {where}"
            " ORDER BY updated DESC, id DESC", args,
        )) as rows:
            for row in rows:
                if used + len("- () \n") > pin_limit:
                    break
                add(*row, pin_limit)
            for hit in self.recall(query, project=project, limit=20):
                memory = hit.memory
                add(memory.id, memory.kind, memory.text, memory.project, max_chars)
        return BLOCK_HEADER + "\n" + "\n".join(lines) if lines else ""

    def close(self) -> None:
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    def __enter__(self) -> Self:
        with self._lock:
            self._conn()
            return self

    def __exit__(self, *exc: object) -> None:
        self.close()
