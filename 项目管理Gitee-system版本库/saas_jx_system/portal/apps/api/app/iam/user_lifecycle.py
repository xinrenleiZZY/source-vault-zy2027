"""Tenant membership removal and account-level permanent deletion."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import (
    IAMUser,
    IAMUserOrg,
    IAMUserRole,
    IAMUserTenant,
)
from app.iam.service import revoke_all_user_sessions, revoke_tenant_sessions


async def unbind_user_from_tenant(
    db: AsyncSession,
    user_id: int,
    tenant_id: int,
) -> None:
    """Remove one tenant membership while preserving the global account."""
    now = datetime.now(timezone.utc)
    # Role guards verify that the membership is still active, so tenant role
    # and organization links must be removed before closing the membership.
    await db.execute(
        update(IAMUserRole)
        .where(
            IAMUserRole.tenant_id == tenant_id,
            IAMUserRole.user_id == user_id,
            IAMUserRole.deleted_at.is_(None),
        )
        .values(status="revoked", deleted_at=now, updated_at=now)
    )
    await db.execute(
        update(IAMUserOrg)
        .where(
            IAMUserOrg.tenant_id == tenant_id,
            IAMUserOrg.user_id == user_id,
            IAMUserOrg.deleted_at.is_(None),
        )
        .values(deleted_at=now)
    )
    await revoke_tenant_sessions(
        db, user_id, tenant_id, "tenant_membership_unbound"
    )
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.tenant_id == tenant_id,
            IAMUserTenant.user_id == user_id,
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(status="left", deleted_at=now, updated_at=now)
    )


async def purge_user_account(
    db: AsyncSession,
    user: IAMUser,
) -> None:
    """Permanently remove an account from every tenant.

    The database retains soft-deleted history for audit and referential
    integrity; the account and all memberships are closed for all tenants.
    """
    now = datetime.now(timezone.utc)
    # Remove role links while memberships are still active; both the tenant
    # and user-role guards depend on active membership rows.
    await db.execute(
        update(IAMUserRole)
        .where(
            IAMUserRole.user_id == user.id,
            IAMUserRole.deleted_at.is_(None),
        )
        .values(status="revoked", deleted_at=now, updated_at=now)
    )
    await db.execute(
        update(IAMUserOrg)
        .where(
            IAMUserOrg.user_id == user.id,
            IAMUserOrg.deleted_at.is_(None),
        )
        .values(deleted_at=now)
    )
    user.status = "closed"
    user.deleted_at = now
    user.updated_at = now
    await revoke_all_user_sessions(
        db, int(user.id), "account_permanently_deleted"
    )
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.user_id == user.id,
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(status="left", deleted_at=now, updated_at=now)
    )
