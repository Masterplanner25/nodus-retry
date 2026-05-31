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
