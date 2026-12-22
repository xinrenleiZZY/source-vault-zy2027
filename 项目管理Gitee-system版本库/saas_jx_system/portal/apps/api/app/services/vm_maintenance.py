"""Periodic cleanup for abandoned VM connection sessions."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.database import AsyncSessionLocal, set_tenant_context
from app.iam.models import IAMTenant
from app.models.analytics import VMConnectionSession


logger = logging.getLogger("portal-api.vm-maintenance")

HEARTBEAT_TIMEOUT = timedelta(minutes=2)
PENDING_TIMEOUT = timedelta(seconds=60)


async def expire_stale_connections_once() -> int:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        tenant_ids = list(
            (
                await db.execute(
                    select(IAMTenant.id).where(
                        IAMTenant.status == "active",
                        IAMTenant.deleted_at.is_(None),
                    )
                )
            ).scalars().all()
        )
        expired = 0
        for tenant_id in tenant_ids:
            await set_tenant_context(db, int(tenant_id))
            pending = await db.execute(
                update(VMConnectionSession)
                .where(
                    VMConnectionSession.tenant_id == int(tenant_id),
                    VMConnectionSession.ended_at.is_(None),
                    VMConnectionSession.activated_at.is_(None),
                    VMConnectionSession.last_heartbeat_at < now - PENDING_TIMEOUT,
                )
                .values(
                    ended_at=now,
                    end_reason="pending_timeout_background",
                )
            )
            active = await db.execute(
                update(VMConnectionSession)
                .where(
                    VMConnectionSession.tenant_id == int(tenant_id),
                    VMConnectionSession.ended_at.is_(None),
                    VMConnectionSession.activated_at.is_not(None),
                    VMConnectionSession.last_heartbeat_at < now - HEARTBEAT_TIMEOUT,
                )
                .values(
                    ended_at=now,
                    end_reason="heartbeat_timeout_background",
                )
            )
            expired += int(pending.rowcount or 0) + int(active.rowcount or 0)
            await db.commit()
        return expired


async def vm_session_maintenance() -> None:
    try:
        interval = max(30, int(os.getenv("VM_SESSION_CLEANUP_SECONDS", "60")))
    except ValueError:
        interval = 60
    await asyncio.sleep(min(10, interval))
    while True:
        try:
            from redis.asyncio import from_url

            redis = from_url(
                os.getenv("REDIS_URL", "redis://redis:6379/0"),
                decode_responses=True,
            )
            try:
                acquired = bool(
                    await redis.set(
                        "portal:vm-session:maintenance-leader",
                        str(os.getpid()),
                        nx=True,
                        ex=max(interval + 10, 40),
                    )
                )
                if acquired:
                    expired = await expire_stale_connections_once()
                    if expired:
                        logger.info("Expired %d stale VM sessions", expired)
            finally:
                await redis.aclose()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("VM session maintenance failed: %s", exc)
        await asyncio.sleep(interval)
