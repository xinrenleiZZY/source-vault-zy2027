"""跨进程同步资源锁。

进程内 asyncio.Lock 只能保护单个调度进程。同步任务由 scheduler、API 手动触发
以及未来的独立 worker 共同运行时，必须再使用 PostgreSQL advisory lock，保证
同一业务资源只有一个写入者。
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import Iterable

from sqlalchemy import text

from app.database import engine

logger = logging.getLogger(__name__)
PRODUCTS_RESOURCE = "products"
_HELD_RESOURCES: ContextVar[frozenset[str]] = ContextVar(
    "sync_resource_guard_held",
    default=frozenset(),
)


def with_products_resource(resources: Iterable[str]) -> tuple[str, ...]:
    """任一 products.* 子资源写入都必须同时持有全局 products 锁。"""
    keys = {str(key).strip() for key in resources if str(key).strip()}
    if any(key == PRODUCTS_RESOURCE or key.startswith("products.") for key in keys):
        keys.add(PRODUCTS_RESOURCE)
    return tuple(sorted(keys))


@asynccontextmanager
async def sync_resource_guard(resources: Iterable[str], *, wait_seconds: float = 0):
    """尝试锁定一组有序资源；拿不到任一锁时返回 acquired=False。"""
    requested = set(with_products_resource(resources))
    held = _HELD_RESOURCES.get()
    keys = sorted(requested - held)
    if not keys:
        yield True
        return

    deadline = asyncio.get_running_loop().time() + max(0.0, wait_seconds)
    async with engine.connect() as conn:
        if conn.dialect.name != "postgresql":
            yield True
            return

        acquired: list[str] = []
        token = None
        try:
            while True:
                acquired.clear()
                for key in keys:
                    got = bool(await conn.scalar(
                        text("SELECT pg_try_advisory_lock(hashtextextended(:key, 0))"),
                        {"key": key},
                    ))
                    if not got:
                        break
                    acquired.append(key)
                if len(acquired) == len(keys):
                    break
                for key in reversed(acquired):
                    await conn.execute(
                        text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"),
                        {"key": key},
                    )
                if asyncio.get_running_loop().time() >= deadline:
                    logger.info("同步资源锁暂时被占用: %s", ", ".join(keys))
                    yield False
                    return
                await asyncio.sleep(0.25)
            token = _HELD_RESOURCES.set(held | frozenset(acquired))
            yield True
        finally:
            for key in reversed(acquired):
                try:
                    await conn.execute(
                        text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"),
                        {"key": key},
                    )
                except Exception:  # noqa: BLE001  连接已断时由 PostgreSQL 自动释放
                    pass
            if token is not None:
                _HELD_RESOURCES.reset(token)
