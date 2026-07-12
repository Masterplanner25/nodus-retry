# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.2.0] — 2026-07-12

### Added

- **`SqliteEffectStore`** — a durable, restart-safe reference `EffectStore` backed
  by stdlib `sqlite3` (zero third-party dependencies). Drop-in for
  `InMemoryEffectStore`, so a host can enable crash-safe `@exactly_once` in one line
  (`rt.set_effect_store(SqliteEffectStore("effects.db"))`) instead of hand-writing
  the `resolve`/`pending`/`complete` protocol. Commits on every write (WAL), so a
  completed effect is durable before `complete()` returns; thread-safe via a single
  guarded connection; `":memory:"` supported for a non-durable in-process store. The
  default (`InMemoryEffectStore`) is unchanged — durability remains the host's opt-in
  decision. (nodus-lang #304)

---

## [0.1.0] — 2026-05-31

Initial release.

### Added

- **`RetryPolicy`** — frozen dataclass. Fields: `max_attempts`, `backoff_ms`,
  `exponential_backoff`, `high_risk_immediate_fail`, `execution_guarantee`
  (`"AT_LEAST_ONCE"` | `"EXACTLY_ONCE"`).

- **Named policies** — `FLOW_NODE_DEFAULT` (3 attempts, 500ms exponential),
  `AGENT_LOW_MEDIUM` (3 attempts, 200ms exponential),
  `AGENT_HIGH_RISK` (1 attempt, immediate fail),
  `ASYNC_JOB_DEFAULT` (5 attempts, 1000ms exponential),
  `NODUS_SCHEDULED_DEFAULT` (3 attempts, 300ms exponential),
  `NO_RETRY` (max_attempts=1).

- **`resolve_retry_policy(name)`** — looks up a named policy by string.

- **`execute_with_retry(fn, policy)`** — sync execution with retry loop and
  exponential backoff.

- **`execute_with_retry_async(fn, policy)`** — async variant using
  `asyncio.sleep` for backoff.

- **`is_retryable_error(error_str)`** — returns False for known non-retryable
  strings (auth errors, validation errors, etc.).

- **`EffectStore`** — `@runtime_checkable` Protocol for EXACTLY_ONCE
  idempotency backends. Methods: `resolve(action_id)`, `pending(action_id,
  input_hash)`, `complete(action_id, status, result)`.

- **`InMemoryEffectStore`** — thread-safe in-process `EffectStore`. `len()`.

- **`EffectRecord`** — one effect record. Fields: `action_id`, `action_type`,
  `input_hash`, `status` (`"pending"` | `"success"` | `"failed"`),
  `result_payload`, `created_at`, `completed_at`.

- **`compute_action_id(action_type, input_payload, scope)`** — deterministic
  SHA-256 hash of `(action_type, payload, scope)` for idempotency keys.

- **33 tests** across three test files (effect, executor, policy).

- **No required dependencies** — pure stdlib. This package is a required
  dependency of `nodus-lang>=4.1.0`.

[0.1.0]: https://github.com/Masterplanner25/nodus-retry/releases/tag/v0.1.0
