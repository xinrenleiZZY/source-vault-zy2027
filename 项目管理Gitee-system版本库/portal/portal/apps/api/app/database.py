"""
异步 SQLAlchemy 数据库引擎与会话工厂。

读取 DATABASE_URL 环境变量（postgresql+asyncpg://...）。
也可由 DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD 组合生成连接串。
生产环境不允许静默回退到本地旧数据库。
"""
from __future__ import annotations

import os
from typing import AsyncGenerator
from urllib.parse import quote_plus

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text


# ---------------------------------------------------------------------------
# Environment / DSN
# ---------------------------------------------------------------------------
def _get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        # 兼容同步 DSN，自动转 asyncpg
        if url.startswith("postgresql://") and not url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    db_host = os.getenv("DB_HOST")
    if not db_host:
        raise RuntimeError(
            "DATABASE_URL 未配置；请设置 DATABASE_URL，"
            "或设置 DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD。"
        )

    user = quote_plus(os.getenv("DB_USER", "portal"))
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    port = os.getenv("DB_PORT", "5432")
    database = quote_plus(os.getenv("DB_NAME", "portal"))
    return f"postgresql+asyncpg://{user}:{password}@{db_host}:{port}/{database}"


DATABASE_URL: str = _get_database_url()


# ---------------------------------------------------------------------------
# Engine / Session
# ---------------------------------------------------------------------------
engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    future=True,
    echo=False,
    # 所有连接固定门户时区，避免宿主机/客户端时区影响 SQL 日期计算与时间展示。
    connect_args={
        "server_settings": {
            "timezone": os.getenv("PORTAL_TIMEZONE", "Asia/Shanghai"),
        }
    },
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ---------------------------------------------------------------------------
# Declarative base (所有模型继承)
# ---------------------------------------------------------------------------
class Base(DeclarativeBase):
    """Declarative base for all ORM models."""
    pass


# ---------------------------------------------------------------------------
# FastAPI dependency: yield DB session
# ---------------------------------------------------------------------------
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：每个请求一个 AsyncSession，结束自动关闭。"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            try:
                await session.rollback()
                await session.execute(text("RESET app.tenant_id"))
                await session.commit()
            except Exception:
                await session.rollback()
            await session.close()


async def set_tenant_context(session: AsyncSession, tenant_id: int) -> None:
    """Set the session-level tenant used by PostgreSQL RLS policies."""
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, false)"),
        {"tenant_id": str(int(tenant_id))},
    )
