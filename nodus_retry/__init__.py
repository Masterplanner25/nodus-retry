"""nodus-retry — retry policies, backoff execution, and idempotency gates.

Policy:
    RetryPolicy              — immutable retry configuration (frozen dataclass)
    resolve_retry_policy()   — resolve policy from execution_type + risk_level
    Named policies:
        FLOW_NODE_DEFAULT, AGENT_LOW_MEDIUM, AGENT_HIGH_RISK,
        ASYNC_JOB_DEFAULT, NODUS_SCHEDULED_DEFAULT, NO_RETRY

Execution:
    execute_with_retry()       — run a sync operation under a RetryPolicy
    execute_with_retry_async() — run an async operation under a RetryPolicy

Error classification:
    is_retryable_error()     — return False for non-retryable error strings

Idempotency gate:
    EffectStore              — protocol for EXACTLY_ONCE backends
    InMemoryEffectStore      — thread-safe dict-backed store (default; for tests)
    SqliteEffectStore        — durable, restart-safe store (stdlib sqlite3)
    EffectRecord             — one effect record (action_id, status, result)
    compute_action_id()      — SHA-256 hash of (action_type, payload, scope)
"""
from .effect import (
    EffectRecord,
    EffectStore,
    InMemoryEffectStore,
    SqliteEffectStore,
    compute_action_id,
)
from .errors import is_retryable_error
from .executor import execute_with_retry, execute_with_retry_async
from .policy import (
    AGENT_HIGH_RISK,
    AGENT_LOW_MEDIUM,
    ASYNC_JOB_DEFAULT,
    FLOW_NODE_DEFAULT,
    NO_RETRY,
    NODUS_SCHEDULED_DEFAULT,
    RetryPolicy,
    resolve_retry_policy,
)

__all__ = [
    # Policy
    "RetryPolicy",
    "resolve_retry_policy",
    "FLOW_NODE_DEFAULT",
    "AGENT_LOW_MEDIUM",
    "AGENT_HIGH_RISK",
    "ASYNC_JOB_DEFAULT",
    "NODUS_SCHEDULED_DEFAULT",
    "NO_RETRY",
    # Execution
    "execute_with_retry",
    "execute_with_retry_async",
    # Errors
    "is_retryable_error",
    # Effect store
    "EffectStore",
    "InMemoryEffectStore",
    "SqliteEffectStore",
    "EffectRecord",
    "compute_action_id",
]
