"""Safe logical closure of tenants and their tenant-local authorization data."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import (
    IAMOrg,
    IAMRole,
    IAMUserOrg,
    IAMUserRole,
    IAMUserTenant,
)
from app.iam.service import revoke_all_tenant_sessions


async def close_tenant(db: AsyncSession, tenant) -> None:
    """Close a tenant without deleting global user accounts.

    The tenant, its roles and organizations remain soft-deleted for audit and
    referential integrity. Members lose all access to the closed tenant.
    """
    now = datetime.now(timezone.utc)

    # Role guards require active memberships, so remove assignments first.
    await db.execute(
        update(IAMUserRole)
        .where(
            IAMUserRole.tenant_id == tenant.id,
            IAMUserRole.deleted_at.is_(None),
        )
        .values(status="revoked", deleted_at=now, updated_at=now)
    )
    await db.execute(
        update(IAMUserOrg)
        .where(
            IAMUserOrg.tenant_id == tenant.id,
            IAMUserOrg.deleted_at.is_(None),
        )
        .values(deleted_at=now)
    )
    await revoke_all_tenant_sessions(
        db, int(tenant.id), "tenant_closed_by_admin"
    )
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.tenant_id == tenant.id,
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(
            status="left",
            is_default=False,
            deleted_at=now,
            updated_at=now,
        )
    )
    await db.execute(
        update(IAMRole)
        .where(
            IAMRole.tenant_id == tenant.id,
            IAMRole.deleted_at.is_(None),
        )
        .values(status="disabled", deleted_at=now, updated_at=now)
    )
    await db.execute(
        update(IAMOrg)
        .where(
            IAMOrg.tenant_id == tenant.id,
            IAMOrg.deleted_at.is_(None),
        )
        .values(status="disabled", deleted_at=now, updated_at=now)
    )
    tenant.status = "closed"
    tenant.deleted_at = now
    tenant.updated_at = now
