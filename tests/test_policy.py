import pytest
from nodus_retry import (
    AGENT_HIGH_RISK, AGENT_LOW_MEDIUM, ASYNC_JOB_DEFAULT,
    FLOW_NODE_DEFAULT, NO_RETRY, NODUS_SCHEDULED_DEFAULT,
    RetryPolicy, resolve_retry_policy,
)


def test_named_policies_exist():
    assert FLOW_NODE_DEFAULT.max_attempts == 3
    assert AGENT_HIGH_RISK.max_attempts == 1
    assert AGENT_HIGH_RISK.high_risk_immediate_fail is True
    assert AGENT_HIGH_RISK.execution_guarantee == "EXACTLY_ONCE"
    assert NO_RETRY.max_attempts == 1


def test_resolve_flow():
    p = resolve_retry_policy(execution_type="flow")
    assert p.max_attempts == 3
    assert p.exponential_backoff is True


def test_resolve_flow_node_override():
    p = resolve_retry_policy(execution_type="flow", node_max_retries=5)
    assert p.max_attempts == 5
    assert p.exponential_backoff is True


def test_resolve_agent_high():
    p = resolve_retry_policy(execution_type="agent", risk_level="high")
    assert p.high_risk_immediate_fail is True


def test_resolve_agent_low():
    p = resolve_retry_policy(execution_type="agent", risk_level="low")
    assert p == AGENT_LOW_MEDIUM


def test_resolve_job():
    assert resolve_retry_policy(execution_type="job") == ASYNC_JOB_DEFAULT


def test_resolve_nodus_default():
    assert resolve_retry_policy(execution_type="nodus") == NODUS_SCHEDULED_DEFAULT


def test_resolve_nodus_job_override():
    p = resolve_retry_policy(execution_type="nodus", job_max_retries=7)
    assert p.max_attempts == 7


def test_resolve_unknown_type_returns_no_retry():
    assert resolve_retry_policy(execution_type="unknown") == NO_RETRY


def test_retry_policy_is_frozen():
    with pytest.raises((AttributeError, TypeError)):
        FLOW_NODE_DEFAULT.max_attempts = 99   # type: ignore[misc]
