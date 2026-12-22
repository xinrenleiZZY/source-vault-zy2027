"""日报摘要进程内短缓存。"""

from __future__ import annotations

import copy
import time
from collections.abc import Awaitable, Callable
from typing import Any

CACHE_TTL_SECONDS = 30
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def clear_daily_report_cache() -> None:
    _cache.clear()


async def cached_daily_report_summary(
    key: str,
    loader: Callable[[], Awaitable[dict[str, Any]]],
    *,
    ttl_seconds: int = CACHE_TTL_SECONDS,
) -> dict[str, Any]:
    now = time.monotonic()
    cached = _cache.get(key)
    if cached and cached[0] > now:
        return copy.deepcopy(cached[1])
    result = await loader()
    _cache[key] = (now + max(1, ttl_seconds), copy.deepcopy(result))
    return result
