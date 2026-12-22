"""重试策略单元测试：证明四个不变量真的成立（stacks/python-stdlib-sync.md §4）。"""

from __future__ import annotations

import httpx
import pytest

from app.exceptions import UpstreamFailedError, UpstreamRejectedError
from app.utils.retry import RetryPolicy, call_with_retry

FAST = RetryPolicy(attempts=3, base_delay=0.0, max_delay=0.0, jitter=0.0)


def test_retries_until_success() -> None:
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError("超时")
        return "ok"

    assert call_with_retry(flaky, policy=FAST, description="测试调用") == "ok"
    assert calls["n"] == 3


def test_raises_after_attempts_exhausted() -> None:
    calls = {"n": 0}

    def always_fail() -> str:
        calls["n"] += 1
        raise TimeoutError("一直超时")

    with pytest.raises(UpstreamFailedError):
        call_with_retry(always_fail, policy=FAST, description="测试调用")
    assert calls["n"] == FAST.attempts


def test_4xx_is_not_retried() -> None:
    calls = {"n": 0}
    request = httpx.Request("GET", "http://example.invalid/x")
    response = httpx.Response(404, request=request)

    def rejected() -> str:
        calls["n"] += 1
        raise httpx.HTTPStatusError("404", request=request, response=response)

    with pytest.raises(UpstreamRejectedError):
        call_with_retry(rejected, policy=FAST, retry_on=(httpx.HTTPError,), description="测试调用")
    assert calls["n"] == 1


def test_non_retryable_exception_fails_fast() -> None:
    calls = {"n": 0}

    def wrong_type() -> str:
        calls["n"] += 1
        raise ValueError("类型错误不该重试")

    with pytest.raises(UpstreamFailedError):
        call_with_retry(wrong_type, policy=FAST, retry_on=(TimeoutError,), description="测试调用")
    assert calls["n"] == 1
