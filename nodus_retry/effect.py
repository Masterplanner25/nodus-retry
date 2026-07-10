"""EffectStore — pluggable idempotency gate for EXACTLY_ONCE execution.

The EffectStore prevents duplicate side effects when an EXACTLY_ONCE operation
is retried after a crash or timeout.  On first call, a ``pending`` row is created;
on successful completion, the row is updated to ``success`` with the result cached.
On a retry, the cached result is returned immediately without re-executing.

Usage::

    store = InMemoryEffectStore()
    action_id = compute_action_id("sys.v1.memory.write", payload, scope=run_id)

    already_done, cached = store.resolve(action_id)
    if already_done:
        return cached   # idempotent return

    store.pending(action_id, input_hash)
    try:
        result = do_the_work()
        store.complete(action_id, "success", result)
        return result
    except Exception:
        store.complete(action_id, "failed", None)
        raise
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

try:
    from typing import Protocol, runtime_checkable
except ImportError:
    from typing_extensions import Protocol, runtime_checkable  # type: ignore[assignment]


def compute_action_id(
    action_type: str,
    input_payload: dict,
    *,
    scope: str,
) -> str:
    """Compute a stable action ID from type + payload + scope.

    The hash is deterministic so the same logical call always produces the
    same ID regardless of which instance runs it.
    """
    payload_bytes = json.dumps(
        {"action_type": action_type, "payload": input_payload, "scope": scope},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload_bytes).hexdigest()


@dataclass
class EffectRecord:
    action_id: str
    action_type: str
    input_hash: str
    status: str               # "pending" | "success" | "failed"
    result_payload: Optional[dict] = None
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    completed_at: Optional[datetime] = None


@runtime_checkable
class EffectStore(Protocol):
    """Pluggable idempotency backend.

    In production use a DB-backed implementation (SQLAlchemy + effect_records table).
    For tests use :class:`InMemoryEffectStore`.
    """

    def resolve(self, action_id: str) -> tuple[bool, Optional[dict]]:
        """Check if *action_id* has already completed successfully.

        Returns:
            ``(True, cached_result)`` if completed.
            ``(False, None)`` if pending or not found.
        """
        ...

    def pending(self, action_id: str, input_hash: str) -> None:
        """Record that *action_id* has started (status = ``"pending"``)."""
        ...

    def complete(
        self,
        action_id: str,
        status: str,
        result: Optional[dict],
    ) -> None:
        """Mark *action_id* as ``"success"`` or ``"failed"``."""
        ...


class InMemoryEffectStore:
    """Thread-safe in-process EffectStore for tests and single-process apps."""

    def __init__(self) -> None:
        self._records: dict[str, EffectRecord] = {}
        self._lock = threading.Lock()

    def resolve(self, action_id: str) -> tuple[bool, Optional[dict]]:
        with self._lock:
            rec = self._records.get(action_id)
        if rec is not None and rec.status == "success":
            return True, rec.result_payload
        return False, None

    def pending(self, action_id: str, input_hash: str) -> None:
        with self._lock:
            if action_id not in self._records:
                self._records[action_id] = EffectRecord(
                    action_id=action_id,
                    action_type="",
                    input_hash=input_hash,
                    status="pending",
                )

    def complete(
        self,
        action_id: str,
        status: str,
        result: Optional[dict],
    ) -> None:
        with self._lock:
            rec = self._records.get(action_id)
            if rec is not None:
                from dataclasses import replace
                self._records[action_id] = replace(
                    rec,
                    status=status,
                    result_payload=result if isinstance(result, dict) else None,
                    completed_at=datetime.now(timezone.utc),
                )

    def get(self, action_id: str) -> Optional[EffectRecord]:
        with self._lock:
            return self._records.get(action_id)

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)


class SqliteEffectStore:
    """Durable, restart-safe :class:`EffectStore` backed by stdlib ``sqlite3``.

    Drop-in replacement for :class:`InMemoryEffectStore` that survives process
    restarts, so ``@exactly_once`` stays idempotent across crashes::

        from nodus_retry import SqliteEffectStore
        rt.set_effect_store(SqliteEffectStore("effects.db"))

    Zero third-party dependencies — just the standard library. Effect records are
    committed on every write (WAL journal), so a completed effect is durable before
    ``complete()`` returns. Pass ``":memory:"`` for a non-durable in-process store
    (tests only — an in-memory database lives for the life of this object).

    Thread-safe: a single connection (``check_same_thread=False``) guarded by a
    lock serialises all access, matching :class:`InMemoryEffectStore`'s model.
    """

    def __init__(self, path: str, *, table: str = "effect_records") -> None:
        if not table.isidentifier():
            raise ValueError(f"table name must be a valid identifier, got {table!r}")
        self._path = path
        self._table = table
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            f"CREATE TABLE IF NOT EXISTS {table} ("
            "action_id TEXT PRIMARY KEY, "
            "action_type TEXT NOT NULL DEFAULT '', "
            "input_hash TEXT NOT NULL DEFAULT '', "
            "status TEXT NOT NULL, "
            "result_payload TEXT, "
            "created_at TEXT NOT NULL, "
            "completed_at TEXT"
            ")"
        )
        self._conn.commit()

    def resolve(self, action_id: str) -> tuple[bool, Optional[dict]]:
        with self._lock:
            row = self._conn.execute(
                f"SELECT status, result_payload FROM {self._table} WHERE action_id = ?",
                (action_id,),
            ).fetchone()
        if row is not None and row[0] == "success":
            payload = json.loads(row[1]) if row[1] is not None else None
            return True, payload if isinstance(payload, dict) else None
        return False, None

    def pending(self, action_id: str, input_hash: str) -> None:
        with self._lock:
            # INSERT OR IGNORE: idempotent — a re-entry never overwrites an existing
            # (possibly already-completed) row.
            self._conn.execute(
                f"INSERT OR IGNORE INTO {self._table} "
                "(action_id, action_type, input_hash, status, created_at) "
                "VALUES (?, '', ?, 'pending', ?)",
                (action_id, input_hash, _now_iso()),
            )
            self._conn.commit()

    def complete(self, action_id: str, status: str, result: Optional[dict]) -> None:
        payload = json.dumps(result) if isinstance(result, dict) else None
        with self._lock:
            self._conn.execute(
                f"UPDATE {self._table} SET status = ?, result_payload = ?, "
                "completed_at = ? WHERE action_id = ?",
                (status, payload, _now_iso(), action_id),
            )
            self._conn.commit()

    def get(self, action_id: str) -> Optional[EffectRecord]:
        with self._lock:
            row = self._conn.execute(
                f"SELECT action_id, action_type, input_hash, status, result_payload, "
                f"created_at, completed_at FROM {self._table} WHERE action_id = ?",
                (action_id,),
            ).fetchone()
        if row is None:
            return None
        return EffectRecord(
            action_id=row[0],
            action_type=row[1],
            input_hash=row[2],
            status=row[3],
            result_payload=json.loads(row[4]) if row[4] is not None else None,
            created_at=_parse_iso(row[5]),
            completed_at=_parse_iso(row[6]) if row[6] is not None else None,
        )

    def __len__(self) -> int:
        with self._lock:
            return self._conn.execute(
                f"SELECT COUNT(*) FROM {self._table}"
            ).fetchone()[0]

    def close(self) -> None:
        """Close the underlying connection. Safe to call more than once."""
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "SqliteEffectStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)
