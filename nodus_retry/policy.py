"""RetryPolicy dataclass and named policy constants."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

_RISK_LEVELS = ("low", "medium", "high")
_EXECUTION_TYPES = ("flow", "agent", "job", "nodus")


@dataclass(frozen=True)
class RetryPolicy:
    """Immutable retry configuration for one execution unit.

    Attributes
    ----------
    max_attempts:            Total attempts allowed (1 = no retry).
    backoff_ms:              Base delay between attempts in milliseconds.
    exponential_backoff:     When True, multiply backoff by 2^attempt.
    high_risk_immediate_fail: Any failure on the first attempt is terminal.
    execution_guarantee:     ``"AT_LEAST_ONCE"`` or ``"EXACTLY_ONCE"``.
    """

    max_attempts: int
    backoff_ms: int = 0
    exponential_backoff: bool = False
    high_risk_immediate_fail: bool = False
    execution_guarantee: str = "AT_LEAST_ONCE"


# ── Named policies ─────────────────────────────────────────────────────────────
# Match AINDY/core/retry_policy.py values exactly so they can be swapped in.

FLOW_NODE_DEFAULT = RetryPolicy(
    max_attempts=3, backoff_ms=200, exponential_backoff=True
)

AGENT_LOW_MEDIUM = RetryPolicy(
    max_attempts=3, backoff_ms=200, exponential_backoff=True
)

AGENT_HIGH_RISK = RetryPolicy(
    max_attempts=1,
    backoff_ms=0,
    exponential_backoff=False,
    high_risk_immediate_fail=True,
    execution_guarantee="EXACTLY_ONCE",
)

ASYNC_JOB_DEFAULT = RetryPolicy(
    max_attempts=1, backoff_ms=500, exponential_backoff=True
)

NODUS_SCHEDULED_DEFAULT = RetryPolicy(
    max_attempts=3, backoff_ms=300, exponential_backoff=True
)

NO_RETRY = RetryPolicy(max_attempts=1, backoff_ms=0, exponential_backoff=False)

_RISK_TO_AGENT_POLICY: dict[str, RetryPolicy] = {
    "low": AGENT_LOW_MEDIUM,
    "medium": AGENT_LOW_MEDIUM,
    "high": AGENT_HIGH_RISK,
}


def resolve_retry_policy(
    *,
    execution_type: str,
    risk_level: Optional[str] = None,
    node_max_retries: Optional[int] = None,
    job_max_retries: Optional[int] = None,
) -> RetryPolicy:
    """Return the RetryPolicy for one execution unit.

    Args:
        execution_type:  ``"flow"``, ``"agent"``, ``"job"``, or ``"nodus"``.
        risk_level:      Agent step risk: ``"low"``, ``"medium"``, or ``"high"``.
        node_max_retries: Per-node override for flow types.
        job_max_retries:  Per-job override for nodus scheduled jobs.
    """
    etype = (execution_type or "").lower().strip()

    if etype == "flow":
        if node_max_retries is not None:
            return RetryPolicy(
                max_attempts=max(1, node_max_retries),
                backoff_ms=FLOW_NODE_DEFAULT.backoff_ms,
                exponential_backoff=FLOW_NODE_DEFAULT.exponential_backoff,
            )
        return FLOW_NODE_DEFAULT

    if etype == "agent":
        risk = (risk_level or "high").lower().strip()
        return _RISK_TO_AGENT_POLICY.get(risk, AGENT_HIGH_RISK)

    if etype == "job":
        return ASYNC_JOB_DEFAULT

    if etype == "nodus":
        if job_max_retries is not None:
            return RetryPolicy(
                max_attempts=max(1, job_max_retries),
                backoff_ms=NODUS_SCHEDULED_DEFAULT.backoff_ms,
                exponential_backoff=NODUS_SCHEDULED_DEFAULT.exponential_backoff,
            )
        return NODUS_SCHEDULED_DEFAULT

    return NO_RETRY
