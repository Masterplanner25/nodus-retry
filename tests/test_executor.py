import asyncio
import pytest
from nodus_retry import (
    AGENT_HIGH_RISK, FLOW_NODE_DEFAULT, NO_RETRY,
    RetryPolicy, execute_with_retry, execute_with_retry_async, is_retryable_error,
)


# ── execute_with_retry ─────────────────────────────────────────────────────────

def test_success_on_first_attempt():
    calls = []
    def op():
        calls.append(1)
        return "ok"
    result = execute_with_retry(op, policy=NO_RETRY)
    assert result == "ok"
    assert len(calls) == 1


def test_retries_on_failure():
    calls = []
    def op():
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("transient")
        return "done"
    policy = RetryPolicy(max_attempts=3, backoff_ms=0)
    result = execute_with_retry(op, policy=policy)
    assert result == "done"
    assert len(calls) == 3


def test_raises_after_max_attempts():
    def op():
        raise RuntimeError("always fails")
    policy = RetryPolicy(max_attempts=2, backoff_ms=0)
    with pytest.raises(RuntimeError, match="always fails"):
        execute_with_retry(op, policy=policy)


def test_high_risk_immediate_fail():
    calls = []
    def op():
        calls.append(1)
        raise RuntimeError("fatal")
    with pytest.raises(RuntimeError):
        execute_with_retry(op, policy=AGENT_HIGH_RISK)
    assert len(calls) == 1   # no retry attempted


def test_non_retryable_error_stops_early():
    calls = []
    def op():
        calls.append(1)
        raise RuntimeError("unauthorized access")
    policy = RetryPolicy(max_attempts=3, backoff_ms=0)
    with pytest.raises(RuntimeError, match="unauthorized"):
        execute_with_retry(op, policy=policy)
    assert len(calls) == 1   # stopped after first non-retryable error


def test_custom_retryable_checker():
    calls = []
    def op():
        calls.append(1)
        if len(calls) < 2:
            raise RuntimeError("CUSTOM_ERROR")
        return "ok"
    policy = RetryPolicy(max_attempts=3, backoff_ms=0)
    # Custom checker allows CUSTOM_ERROR to be retried
    result = execute_with_retry(op, policy=policy,
                                retryable_error_checker=lambda e: True)
    assert result == "ok"


# ── execute_with_retry_async ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_async_success():
    async def op():
        return "async-ok"
    policy = RetryPolicy(max_attempts=1, backoff_ms=0)
    result = await execute_with_retry_async(op, policy=policy)
    assert result == "async-ok"


@pytest.mark.asyncio
async def test_async_retries():
    calls = []
    async def op():
        calls.append(1)
        if len(calls) < 2:
            raise RuntimeError("transient")
        return "retried"
    policy = RetryPolicy(max_attempts=2, backoff_ms=0)
    result = await execute_with_retry_async(op, policy=policy)
    assert result == "retried"
    assert len(calls) == 2


# ── is_retryable_error ────────────────────────────────────────────────────────

def test_none_is_retryable():
    assert is_retryable_error(None) is True


def test_empty_is_retryable():
    assert is_retryable_error("") is True


def test_401_not_retryable():
    assert is_retryable_error("HTTP 401 unauthorized") is False


def test_404_not_retryable():
    assert is_retryable_error("resource not found 404") is False


def test_timeout_is_retryable():
    assert is_retryable_error("connection timeout") is True


def test_server_error_is_retryable():
    assert is_retryable_error("500 internal server error") is True
