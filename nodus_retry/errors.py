"""Error classification helpers for retry decisions."""
from __future__ import annotations

from typing import Optional

_NON_RETRYABLE_SUBSTRINGS: tuple[str, ...] = (
    "permission",
    "unauthorized",
    "forbidden",
    "not found",
    "404",
    "401",
    "403",
    "invalid",
    "blocked by policy",
)


def is_retryable_error(error: Optional[str]) -> bool:
    """Return False when an error string signals a non-retryable failure.

    Callers can use this to short-circuit retry loops even when the policy
    allows more attempts.

    Args:
        error: The error message string, or None (treated as retryable).
    """
    if not error:
        return True
    lower = error.lower()
    return not any(substr in lower for substr in _NON_RETRYABLE_SUBSTRINGS)
