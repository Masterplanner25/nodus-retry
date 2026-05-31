"""execute_with_retry — run sync or async operations under a RetryPolicy."""
from __future__ import annotations

import asyncio
import random
import time
from typing import Awaitable, Callable, Optional, TypeVar

from .errors import is_retryable_error
from .policy import RetryPolicy

_T = TypeVar("_T")

_MAX_BACKOFF_SECONDS = 10.0
_MAX_JITTER_MS = 50


def _retry_delay_seconds(policy: RetryPolicy, attempt_number: int) -> float:
    """Return the delay (in seconds) before the *attempt_number*-th retry.

    ``attempt_number`` is 1-based for the first retry.
    """
    if attempt_number <= 0 or policy.backoff_ms <= 0:
        return 0.0
    multiplier = 2 ** attempt_number if policy.exponential_backoff else 1
    delay_ms = (policy.backoff_ms * multiplier) + random.randint(0, _MAX_JITTER_MS)
    return min(delay_ms / 1000.0, _MAX_BACKOFF_SECONDS)


def execute_with_retry(
    operation: Callable[[], _T],
    *,
    policy: RetryPolicy,
    retryable_error_checker: Callable[[Optional[str]], bool] = is_retryable_error,
) -> _T:
    """Run *operation* under *policy* with synchronous blocking sleep.

    Args:
        operation:              Zero-argument callable to execute.
        policy:                 Retry configuration.
        retryable_error_checker: Return False to stop retrying for a given error.

    Returns:
        The return value of *operation* on success.

    Raises:
        The last exception raised by *operation* when all attempts are exhausted.
    """
    for attempt_index in range(policy.max_attempts):
        try:
            return operation()
        except Exception as exc:
            if policy.high_risk_immediate_fail:
                raise
            if attempt_index + 1 >= policy.max_attempts:
                raise
            if not retryable_error_checker(str(exc)):
                raise
            delay = _retry_delay_seconds(policy, attempt_index + 1)
            if delay > 0:
                time.sleep(delay)

    raise RuntimeError("retry loop exhausted unexpectedly")


async def execute_with_retry_async(
    operation: Callable[[], Awaitable[_T]],
    *,
    policy: RetryPolicy,
    retryable_error_checker: Callable[[Optional[str]], bool] = is_retryable_error,
) -> _T:
    """Async version of :func:`execute_with_retry`.

    Args:
        operation: Zero-argument async callable (coroutine function).
    """
    for attempt_index in range(policy.max_attempts):
        try:
            return await operation()
        except Exception as exc:
            if policy.high_risk_immediate_fail:
                raise
            if attempt_index + 1 >= policy.max_attempts:
                raise
            if not retryable_error_checker(str(exc)):
                raise
            delay = _retry_delay_seconds(policy, attempt_index + 1)
            if delay > 0:
                await asyncio.sleep(delay)

    raise RuntimeError("retry loop exhausted unexpectedly")
