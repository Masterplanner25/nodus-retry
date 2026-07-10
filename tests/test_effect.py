import threading

import pytest

from nodus_retry import (
    EffectStore, InMemoryEffectStore, SqliteEffectStore, EffectRecord, compute_action_id,
)


def test_resolve_unknown_returns_not_done():
    store = InMemoryEffectStore()
    done, result = store.resolve("action-1")
    assert done is False
    assert result is None


def test_pending_then_complete_success():
    store = InMemoryEffectStore()
    store.pending("a1", "hash123")
    done, _ = store.resolve("a1")
    assert done is False   # pending, not done

    store.complete("a1", "success", {"nodes": []})
    done, result = store.resolve("a1")
    assert done is True
    assert result == {"nodes": []}


def test_pending_then_failed_not_done():
    store = InMemoryEffectStore()
    store.pending("a1", "hash")
    store.complete("a1", "failed", None)
    done, _ = store.resolve("a1")
    assert done is False   # failed != success


def test_compute_action_id_is_deterministic():
    id1 = compute_action_id("sys.v1.memory.write", {"content": "x"}, scope="run-1")
    id2 = compute_action_id("sys.v1.memory.write", {"content": "x"}, scope="run-1")
    assert id1 == id2


def test_compute_action_id_differs_on_scope():
    id1 = compute_action_id("op", {"x": 1}, scope="run-1")
    id2 = compute_action_id("op", {"x": 1}, scope="run-2")
    assert id1 != id2


def test_compute_action_id_differs_on_payload():
    id1 = compute_action_id("op", {"x": 1}, scope="scope")
    id2 = compute_action_id("op", {"x": 2}, scope="scope")
    assert id1 != id2


def test_store_len():
    store = InMemoryEffectStore()
    assert len(store) == 0
    store.pending("a1", "h")
    assert len(store) == 1


def test_pending_noop_if_already_exists():
    store = InMemoryEffectStore()
    store.pending("a1", "h1")
    store.complete("a1", "success", {"ok": True})
    # Second pending call should not overwrite
    store.pending("a1", "h1")
    done, result = store.resolve("a1")
    assert done is True
    assert result == {"ok": True}


def test_get_record():
    store = InMemoryEffectStore()
    store.pending("a1", "hash")
    rec = store.get("a1")
    assert rec is not None
    assert rec.status == "pending"
    assert rec.action_id == "a1"


# ---------------------------------------------------------------------------
# SqliteEffectStore — same contract as InMemoryEffectStore, plus durability.
# ---------------------------------------------------------------------------

def test_sqlite_satisfies_effect_store_protocol():
    store = SqliteEffectStore(":memory:")
    assert isinstance(store, EffectStore)


def test_sqlite_resolve_unknown_returns_not_done():
    store = SqliteEffectStore(":memory:")
    done, result = store.resolve("nope")
    assert done is False
    assert result is None


def test_sqlite_pending_then_complete_success():
    store = SqliteEffectStore(":memory:")
    store.pending("a1", "hash123")
    done, _ = store.resolve("a1")
    assert done is False   # pending, not done

    store.complete("a1", "success", {"nodes": [1, 2]})
    done, result = store.resolve("a1")
    assert done is True
    assert result == {"nodes": [1, 2]}


def test_sqlite_failed_not_done():
    store = SqliteEffectStore(":memory:")
    store.pending("a1", "hash")
    store.complete("a1", "failed", None)
    done, _ = store.resolve("a1")
    assert done is False   # failed != success


def test_sqlite_pending_is_idempotent_after_complete():
    store = SqliteEffectStore(":memory:")
    store.pending("a1", "h1")
    store.complete("a1", "success", {"ok": True})
    store.pending("a1", "h1")   # must not overwrite the completed row
    done, result = store.resolve("a1")
    assert done is True
    assert result == {"ok": True}


def test_sqlite_get_and_len():
    store = SqliteEffectStore(":memory:")
    assert len(store) == 0
    store.pending("a1", "hash")
    assert len(store) == 1
    rec = store.get("a1")
    assert isinstance(rec, EffectRecord)
    assert rec.action_id == "a1"
    assert rec.status == "pending"
    assert rec.input_hash == "hash"
    assert rec.created_at is not None
    assert rec.completed_at is None
    assert store.get("missing") is None


def test_sqlite_survives_restart(tmp_path):
    """The whole point: a completed effect is durable across process restarts."""
    db = str(tmp_path / "effects.db")

    store = SqliteEffectStore(db)
    store.pending("a1", "h1")
    store.complete("a1", "success", {"value": 42})
    store.close()

    # Simulate a restart: a brand-new store object on the same file.
    reopened = SqliteEffectStore(db)
    done, result = reopened.resolve("a1")
    assert done is True
    assert result == {"value": 42}
    reopened.close()


def test_sqlite_completed_at_set_on_complete():
    store = SqliteEffectStore(":memory:")
    store.pending("a1", "h")
    store.complete("a1", "success", {"x": 1})
    rec = store.get("a1")
    assert rec.completed_at is not None


def test_sqlite_rejects_bad_table_name():
    with pytest.raises(ValueError):
        SqliteEffectStore(":memory:", table="bad name; DROP TABLE x")


def test_sqlite_concurrent_access_is_thread_safe(tmp_path):
    store = SqliteEffectStore(str(tmp_path / "c.db"))

    def worker(i: int) -> None:
        aid = f"a{i}"
        store.pending(aid, "h")
        store.complete(aid, "success", {"i": i})

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(store) == 20
    for i in range(20):
        done, result = store.resolve(f"a{i}")
        assert done is True
        assert result == {"i": i}
    store.close()
