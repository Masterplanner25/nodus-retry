from nodus_retry import (
    InMemoryEffectStore, EffectRecord, compute_action_id,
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
