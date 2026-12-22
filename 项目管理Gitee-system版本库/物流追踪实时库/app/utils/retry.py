"""外部调用的超时 + 重试（CR-5.5；stacks/python-stdlib-sync.md §3）。

四个不变量齐备：只重试可重试异常（连接/超时/5xx）、指数退避 + 抖动、有次数上限、
耗尽后 `reraise`（不允许吞异常）。4xx 不重试。
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from app.exceptions import UpstreamFailedError, UpstreamRejectedError

logger = logging.getLogger("logistics.retry")

T = TypeVar("T")


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 4
    base_delay: float = 0.5
    max_delay: float = 8.0
    jitter: float = 0.2
    total_timeout: float = 60.0


def _status_of(exc: BaseException) -> int | None:
    response = getattr(exc, "response", None)
    candidate = getattr(response, "status_code", None)
    if candidate is None:
        candidate = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return candidate if isinstance(candidate, int) else None


def call_with_retry(
    operation: Callable[[], T],
    *,
    policy: RetryPolicy | None = None,
    retry_on: tuple[type[BaseException], ...] = (OSError, TimeoutError),
    description: str = "外部调用",
) -> T:
    """执行 `operation`，按策略重试；失败时抛领域异常（不吞异常）。"""
    resolved = policy or RetryPolicy()
    started = time.monotonic()
    last_error: BaseException | None = None

    for attempt in range(1, resolved.attempts + 1):
        try:
            return operation()
        except Exception as exc:
            status = _status_of(exc)
            if status is not None and 400 <= status < 500:
                logger.warning(
                    "%s 被上游拒绝(HTTP %s)，不重试：%s", description, status, exc, exc_info=True
                )
                raise UpstreamRejectedError(f"{description}被上游拒绝(HTTP {status})") from exc
            if not isinstance(exc, retry_on):
                logger.error("%s 出现不可重试错误：%s", description, exc, exc_info=True)
                raise UpstreamFailedError(f"{description}失败（不可重试）") from exc
            last_error = exc
            elapsed = time.monotonic() - started
            if attempt >= resolved.attempts or elapsed >= resolved.total_timeout:
                break
            delay = min(resolved.base_delay * 2 ** (attempt - 1), resolved.max_delay)
            delay += random.uniform(0, resolved.jitter)
            logger.warning(
                "%s 第 %d/%d 次失败：%s，%.2fs 后重试",
                description,
                attempt,
                resolved.attempts,
                exc,
                delay,
            )
            time.sleep(delay)

    raise UpstreamFailedError(f"{description}重试 {resolved.attempts} 次后仍失败") from last_error


__all__ = ["RetryPolicy", "call_with_retry"]
