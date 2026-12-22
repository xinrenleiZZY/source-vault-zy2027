"""PostgreSQL 连接池与建表"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, List, Optional

import asyncpg

from app.config import settings

logger = logging.getLogger("upc.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS upc_items (
    commodity_code  TEXT PRIMARY KEY,
    lingxing_id     BIGINT,
    code_type       TEXT NOT NULL DEFAULT 'UPC',
    is_used         INTEGER NOT NULL DEFAULT 0,
    is_used_desc    TEXT NOT NULL DEFAULT '未使用',
    remark          TEXT,
    use_time        TIMESTAMPTZ,
    gmt_create      TIMESTAMPTZ,
    use_user_name   TEXT,
    created_user_name TEXT,
    first_seen_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_synced_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_change_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_upc_is_used ON upc_items (is_used_desc);
CREATE INDEX IF NOT EXISTS ix_upc_allocatable ON upc_items (commodity_code)
    WHERE is_used_desc = '未使用' AND btrim(coalesce(remark, '')) = '';

CREATE TABLE IF NOT EXISTS sync_runs (
    id          BIGSERIAL PRIMARY KEY,
    reason      TEXT NOT NULL DEFAULT 'manual',
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status      TEXT NOT NULL DEFAULT 'running',
    fetched     INTEGER NOT NULL DEFAULT 0,
    changed     INTEGER NOT NULL DEFAULT 0,
    error       TEXT
);

CREATE TABLE IF NOT EXISTS usage_records (
    id          BIGSERIAL PRIMARY KEY,
    event_type  TEXT NOT NULL,
    asin        TEXT,
    upc         TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT 'api',
    remark_prev TEXT,
    remark_new  TEXT,
    is_used_prev TEXT,
    is_used_new  TEXT,
    detail      JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_usage_asin ON usage_records (asin);
CREATE INDEX IF NOT EXISTS ix_usage_upc ON usage_records (upc);
CREATE INDEX IF NOT EXISTS ix_usage_created ON usage_records (created_at DESC);

CREATE TABLE IF NOT EXISTS allocation_passes (
    id            BIGSERIAL PRIMARY KEY,
    pass_token    UUID NOT NULL UNIQUE,
    asin          TEXT NOT NULL,
    upc           TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'allocated',
    expires_at    TIMESTAMPTZ NOT NULL,
    allocated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmed_at  TIMESTAMPTZ,
    fail_reason   TEXT,
    audit_payload JSONB
);
CREATE INDEX IF NOT EXISTS ix_pass_asin ON allocation_passes (asin);
CREATE INDEX IF NOT EXISTS ix_pass_upc ON allocation_passes (upc);
-- 同一 ASIN / 同一 UPC 同一时间最多只有一个“有效”（allocated/confirmed）通行证
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_pass_asin
    ON allocation_passes (asin) WHERE status IN ('allocated', 'confirmed');
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_pass_upc
    ON allocation_passes (upc) WHERE status IN ('allocated', 'confirmed');

CREATE TABLE IF NOT EXISTS audit_records (
    id             BIGSERIAL PRIMARY KEY,
    audit_token    UUID NOT NULL UNIQUE,
    pass_token     UUID NOT NULL,
    asin           TEXT NOT NULL,
    upc            TEXT NOT NULL,
    result         TEXT NOT NULL,
    reasons        JSONB NOT NULL DEFAULT '[]',
    request_payload JSONB,
    verified       JSONB,
    certificate    JSONB,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_audit_asin ON audit_records (asin);
CREATE INDEX IF NOT EXISTS ix_audit_upc ON audit_records (upc);
CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_records (created_at DESC);

CREATE TABLE IF NOT EXISTS import_error_records (
    id          BIGSERIAL PRIMARY KEY,
    request_id  TEXT NOT NULL,
    code        INTEGER,
    msg         TEXT,
    file_url    TEXT,
    succ_num    INTEGER,
    fail_num    INTEGER,
    asin        TEXT NOT NULL DEFAULT '',
    fnsku       TEXT,
    gtin        TEXT,
    msku        TEXT,
    err_msg     TEXT,
    row_no      INTEGER NOT NULL DEFAULT 0,
    raw         JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (request_id, asin, row_no)
);
CREATE INDEX IF NOT EXISTS ix_import_err_request ON import_error_records (request_id);
CREATE INDEX IF NOT EXISTS ix_import_err_asin ON import_error_records (asin);
CREATE INDEX IF NOT EXISTS ix_import_err_created ON import_error_records (created_at DESC);
"""

_pool: Optional[asyncpg.Pool] = None


async def init(retries: int = 30, delay: float = 2.0) -> None:
    """初始化连接池（带重试，等待 PostgreSQL 就绪）"""
    global _pool
    if _pool is not None:
        return
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            _pool = await asyncpg.create_pool(
                settings.database_url, min_size=1, max_size=10, command_timeout=60
            )
            await _pool.execute("SELECT 1")
            logger.info("PostgreSQL 连接池已就绪")
            return
        except Exception as exc:  # pragma: no cover - 启动期健壮性
            last_error = exc
            logger.warning("连接 PostgreSQL 失败(%s/%s): %s", attempt, retries, exc)
            await asyncio.sleep(delay)
    raise RuntimeError(f"无法连接 PostgreSQL: {last_error}")


async def close() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


async def init_schema() -> None:
    if _pool is None:  # pragma: no cover
        raise RuntimeError("数据库未初始化")
    async with _pool.acquire() as conn:
        await conn.execute(SCHEMA)
    logger.info("数据库表结构已确认")


async def execute(sql: str, *args: Any) -> str:
    if _pool is None:  # pragma: no cover
        raise RuntimeError("数据库未初始化")
    async with _pool.acquire() as conn:
        return await conn.execute(sql, *args)


async def fetch(sql: str, *args: Any) -> List[dict]:
    if _pool is None:  # pragma: no cover
        raise RuntimeError("数据库未初始化")
    async with _pool.acquire() as conn:
        rows = await conn.fetch(sql, *args)
        return [dict(row) for row in rows]


async def fetchrow(sql: str, *args: Any) -> Optional[dict]:
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


@asynccontextmanager
async def transaction():
    """提供一个带事务的数据库连接（供多语句原子操作使用）"""
    if _pool is None:  # pragma: no cover
        raise RuntimeError("数据库未初始化")
    async with _pool.acquire() as conn:
        async with conn.transaction():
            yield conn
