# nodus-retry

**Retry policies, backoff execution, and idempotency gates for AI execution systems.**

Named retry policies for each execution type, sync and async execution with
exponential backoff, non-retryable error classification, and an EXACTLY_ONCE
idempotency gate via `EffectStore`. No required external dependencies — pure stdlib.

> **Note:** `nodus-lang` uses this package through its optional `retry` extra
> (`pip install "nodus-lang[retry]"`). When it is installed, the Nodus VM's
> default effect store is this package's `InMemoryEffectStore`, which `.nd`
> scripts reach through `std:effects`, and `.nd` code can name the policies
> below in `retry.call`.

> **Status:** v0.2.0 — published on [PyPI](https://pypi.org/project/nodus-retry/).

---

## Install

```bash
pip install nodus-retry
```

---

## What it provides

| Component | Purpose |
|---|---|
| `RetryPolicy` | Immutable retry configuration (max_attempts, backoff, exponential, immediate fail, guarantee label) |
| Named policies | `FLOW_NODE_DEFAULT`, `AGENT_LOW_MEDIUM`, `AGENT_HIGH_RISK`, `ASYNC_JOB_DEFAULT`, `NODUS_SCHEDULED_DEFAULT`, `NO_RETRY` |
| `resolve_retry_policy` | Pick a policy by execution type (`flow`/`agent`/`job`/`nodus`) and risk level (keyword-only) |
| `execute_with_retry` | Run a sync callable under a RetryPolicy |
| `execute_with_retry_async` | Run an async callable under a RetryPolicy |
| `is_retryable_error` | Classify error strings as retryable or not |
| `InMemoryEffectStore` | Thread-safe EXACTLY_ONCE idempotency gate (default; per-process) |
| `SqliteEffectStore` | Durable, restart-safe idempotency gate (stdlib sqlite3) |
| `compute_action_id` | SHA-256 hash of (action_type, payload, scope) |

---

## RetryPolicy

```python
from nodus_retry import RetryPolicy

policy = RetryPolicy(
    max_attempts=3,
    backoff_ms=200,
    exponential_backoff=True,   # waits ~400ms, then ~800ms
    high_risk_immediate_fail=False,
    execution_guarantee="AT_LEAST_ONCE",  # or "EXACTLY_ONCE"
)
```

`max_attempts` counts the first call, so 3 means up to two retries. The wait
before retry *n* (1-based) is `backoff_ms * 2**n` with `exponential_backoff`, or
`backoff_ms` without it, plus 0-50 ms of random jitter, capped at 10 seconds.
With `high_risk_immediate_fail=True`, the first failure is re-raised with no
retry. `execution_guarantee` is a label for callers: `execute_with_retry` does
not read it, and does not consult an `EffectStore`.

### Named policies

```python
from nodus_retry import (
    FLOW_NODE_DEFAULT,       # 3 attempts, 200ms exponential, AT_LEAST_ONCE
    AGENT_LOW_MEDIUM,        # 3 attempts, 200ms exponential, AT_LEAST_ONCE
    AGENT_HIGH_RISK,         # 1 attempt, high_risk_immediate_fail=True, EXACTLY_ONCE
    ASYNC_JOB_DEFAULT,       # 1 attempt (backoff_ms=500, exponential, unused at 1 attempt)
    NODUS_SCHEDULED_DEFAULT, # 3 attempts, 300ms exponential
    NO_RETRY,                # 1 attempt
)
```

### Resolve by execution type

`resolve_retry_policy` is keyword-only. It takes an execution type, not a
policy name; to use a policy by name, import the constant.

```python
from nodus_retry import (
    AGENT_HIGH_RISK, AGENT_LOW_MEDIUM, FLOW_NODE_DEFAULT, NO_RETRY,
    resolve_retry_policy,
)

assert resolve_retry_policy(execution_type="flow") is FLOW_NODE_DEFAULT
assert resolve_retry_policy(execution_type="agent", risk_level="low") is AGENT_LOW_MEDIUM
assert resolve_retry_policy(execution_type="agent") is AGENT_HIGH_RISK  # risk defaults to "high"
assert resolve_retry_policy(execution_type="other") is NO_RETRY          # unknown type

# Per-node / per-job overrides of max_attempts:
print(resolve_retry_policy(execution_type="flow", node_max_retries=5))
```

```
RetryPolicy(max_attempts=5, backoff_ms=200, exponential_backoff=True, high_risk_immediate_fail=False, execution_guarantee='AT_LEAST_ONCE')
```

`execution_type="job"` returns `ASYNC_JOB_DEFAULT`, and `"nodus"` returns
`NODUS_SCHEDULED_DEFAULT` (or a copy with `max_attempts=job_max_retries`).

---

## Execution

```python
import asyncio

from nodus_retry import (
    AGENT_LOW_MEDIUM, FLOW_NODE_DEFAULT, execute_with_retry, execute_with_retry_async,
)

calls = []

def call_external_api():
    calls.append(1)
    if len(calls) < 3:
        raise ConnectionError("connection reset")
    return "ok"

# Sync: fails twice, succeeds on the third attempt
result = execute_with_retry(call_external_api, policy=FLOW_NODE_DEFAULT)
print(result, len(calls))

# Async
async def my_async_fn():
    return "done"

print(asyncio.run(execute_with_retry_async(my_async_fn, policy=AGENT_LOW_MEDIUM)))
```

```
ok 3
done
```

`policy` is keyword-only and the operation takes no arguments. Any `Exception`
is retried unless `is_retryable_error(str(exc))` returns False (pass
`retryable_error_checker=` to replace it), the policy has
`high_risk_immediate_fail=True`, or the attempts are used up; the last
exception is then re-raised.

---

## Error classification

```python
from nodus_retry import is_retryable_error

is_retryable_error("connection timeout")    # True
is_retryable_error("rate limit exceeded")   # True
is_retryable_error("unauthorized")          # False
is_retryable_error("invalid input")         # False
```

It is a case-insensitive substring match. An error containing `permission`,
`unauthorized`, `forbidden`, `not found`, `404`, `401`, `403`, `invalid` or
`blocked by policy` is not retryable; anything else, including an empty
string or `None`, is.

---

## EffectStore — EXACTLY_ONCE idempotency

```python
from nodus_retry import InMemoryEffectStore, compute_action_id

store = InMemoryEffectStore()
runs = []

def do_the_work():
    runs.append(1)
    return {"written": True}

def write_once(payload, run_id):
    # Deterministic action ID; `scope` is keyword-only
    action_id = compute_action_id("memory.write", payload, scope=run_id)

    # Check before executing
    already_done, cached = store.resolve(action_id)
    if already_done:
        return cached   # idempotent return

    store.pending(action_id, input_hash="h")
    try:
        result = do_the_work()
        store.complete(action_id, "success", result)
        return result
    except Exception:
        store.complete(action_id, "failed", None)
        raise

print(write_once({"key": "k", "value": "v"}, "run-001"))
print(write_once({"key": "k", "value": "v"}, "run-001"), len(runs))
```

```
{'written': True}
{'written': True} 1
```

Only a `dict` result is cached: `complete()` stores any other result as
`None`, so `resolve()` then returns `(True, None)`. Only a `"success"` record
counts as done; a `"pending"` or `"failed"` one resolves to `(False, None)`.

`EffectStore` is a `@runtime_checkable` Protocol — any class with `resolve`,
`pending`, and `complete` methods satisfies it.

### Durable EXACTLY_ONCE across restarts

`InMemoryEffectStore` is the default and is per-process — a crash loses its
records. For `@exactly_once` that survives process restarts, use the drop-in
`SqliteEffectStore` (stdlib `sqlite3`, still zero third-party dependencies):

```python
from nodus import NodusRuntime
from nodus_retry import SqliteEffectStore

rt = NodusRuntime()
rt.set_effect_store(SqliteEffectStore("effects.db"))
```

It commits on every write (WAL journal), so a completed effect is durable before
`complete()` returns; a fresh process pointed at the same file resolves prior
effects idempotently. Pass `":memory:"` for a non-durable in-process store. This
does **not** change the default — durability stays the host's opt-in choice.

---

## Design

- **No required dependencies.** Pure stdlib (`hashlib`, `json`, `sqlite3`,
  `threading`, `asyncio`, `dataclasses`).
- **`nodus-lang` uses it through the optional `retry` extra.** When it is
  installed, the VM's default `effect_store` is this package's
  `InMemoryEffectStore` (exposed to `.nd` code via `std:effects`); without it
  the VM uses a built-in fallback.

---

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -q
```

---

## License

MIT — see [LICENSE](LICENSE).
