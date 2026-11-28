import math
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from types import TracebackType

from cassini.contracts import Usage


class LedgerError(ValueError):
    pass


@dataclass(frozen=True)
class LedgerTotal:
    provider: str
    day: str
    calls: int
    failed_calls: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float


class UsageLedger:
    def __init__(
        self, path: str | Path, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._clock = clock if clock is not None else lambda: datetime.now(timezone.utc)
        self._lock = RLock()
        self._db: sqlite3.Connection | None = sqlite3.connect(
            path, timeout=5, check_same_thread=False
        )
        try:
            self._setup(self._db)
        except BaseException:
            self.close()
            raise

    def _setup(self, db: sqlite3.Connection) -> None:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            raise LedgerError(f"unsupported usage ledger schema version {version}")
        db.execute("PRAGMA journal_mode=WAL").fetchone()
        db.executescript("""
            CREATE TABLE IF NOT EXISTS usage (
                id INTEGER PRIMARY KEY,
                ts TEXT NOT NULL,
                day TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                role TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL,
                completion_tokens INTEGER NOT NULL,
                cost_usd REAL NOT NULL,
                ok INTEGER NOT NULL,
                task_id TEXT
            );
            CREATE TRIGGER IF NOT EXISTS usage_no_update
            BEFORE UPDATE ON usage BEGIN
                SELECT RAISE(ABORT, 'usage is append-only');
            END;
            CREATE TRIGGER IF NOT EXISTS usage_no_delete
            BEFORE DELETE ON usage BEGIN
                SELECT RAISE(ABORT, 'usage is append-only');
            END;
            PRAGMA user_version = 1;
        """)

    def _connection(self) -> sqlite3.Connection:
        if self._db is None:
            raise LedgerError("usage ledger is closed")
        return self._db

    def record(
        self, *, provider: str, model: str, role: str, usage: Usage,
        cost_usd: float = 0.0, ok: bool = True, task_id: str | None = None,
    ) -> None:
        with self._lock:
            db = self._connection()
            if not provider or not model or not role:
                raise LedgerError("provider, model, and role are required")
            if any(
                type(count) is not int or count < 0
                for count in (usage.prompt_tokens, usage.completion_tokens)
            ):
                raise LedgerError("token counts must be nonnegative integers")
            if type(cost_usd) not in (int, float) or cost_usd < 0 or not math.isfinite(cost_usd):
                raise LedgerError("cost must be a finite nonnegative number")
            now = self._clock()
            day = now.astimezone(timezone.utc).date().isoformat()
            with db:
                db.execute(
                    """
                    INSERT INTO usage (
                        ts, day, provider, model, role, prompt_tokens,
                        completion_tokens, cost_usd, ok, task_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (now.isoformat(), day, provider, model, role, usage.prompt_tokens,
                     usage.completion_tokens, cost_usd, int(ok), task_id),
                )

    def totals(
        self, *, day: str | None = None, provider: str | None = None
    ) -> list[LedgerTotal]:
        with self._lock:
            rows = self._connection().execute(
                """
                SELECT provider, day, COUNT(*), SUM(1 - ok),
                       SUM(prompt_tokens), SUM(completion_tokens), SUM(cost_usd)
                FROM usage
                WHERE (? IS NULL OR day = ?) AND (? IS NULL OR provider = ?)
                GROUP BY day, provider ORDER BY day, provider
                """,
                (day, day, provider, provider),
            )
            return [LedgerTotal(*row) for row in rows]

    def spent(self, provider: str) -> float:
        with self._lock:
            return self._connection().execute(
                "SELECT COALESCE(SUM(cost_usd), 0.0) FROM usage WHERE provider = ?", (provider,)
            ).fetchone()[0]

    def close(self) -> None:
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    def __enter__(self) -> "UsageLedger":
        with self._lock:
            self._connection()
            return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
