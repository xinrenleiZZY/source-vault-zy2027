"""Verify background-style stale VM cleanup without retaining test data."""
from __future__ import annotations

import asyncio
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app.database import AsyncSessionLocal, set_tenant_context
from app.models.analytics import VMConnectionSession
from app.models.vm import VirtualMachine
from app.services.vm_maintenance import expire_stale_connections_once


async def main() -> None:
    tenant_id = 1
    token = f"maintenance-smoke-{secrets.token_hex(8)}"
    async with AsyncSessionLocal() as db:
        await set_tenant_context(db, tenant_id)
        vm_id = (
            await db.execute(
                select(VirtualMachine.id)
                .where(VirtualMachine.enabled.is_(True))
                .limit(1)
            )
        ).scalar_one()
        now = datetime.now(timezone.utc)
        row = VMConnectionSession(
            tenant_id=tenant_id,
            vm_id=vm_id,
            user_id=1,
            username="maintenance-smoke",
            display_name="maintenance-smoke",
            client_ip="127.0.0.1",
            session_token=token,
            connected_at=now - timedelta(minutes=10),
            last_heartbeat_at=now - timedelta(minutes=10),
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        row_id = row.id

    expired = await expire_stale_connections_once()
    async with AsyncSessionLocal() as db:
        await set_tenant_context(db, tenant_id)
        row = await db.get(VMConnectionSession, row_id)
        print(
            {
                "expired_count": expired,
                "ended": row.ended_at is not None,
                "reason": row.end_reason,
            }
        )
        await db.execute(
            delete(VMConnectionSession).where(VMConnectionSession.id == row_id)
        )
        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
