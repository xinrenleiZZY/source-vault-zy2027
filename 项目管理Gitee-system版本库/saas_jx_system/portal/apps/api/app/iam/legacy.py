"""Read-only compatibility bridge for the legacy users table.

Legacy roles, user_roles, app_roles and vm_roles are frozen after the IAM
cutover. IAM role data is read directly from IAM tables.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from app.iam.models import IAMRole, IAMUser, IAMUserRole, IAMUserTenant
from app.models.user import User
from app.iam.service import Principal


async def sync_user_and_roles(
    db: AsyncSession, user: IAMUser, tenant_id: int | None = None
) -> User:
    """Create/update the legacy users row required by current foreign keys."""
    legacy = None
    if user.legacy_user_id:
        legacy = await db.get(User, int(user.legacy_user_id))
    if legacy is None:
        legacy = (
            await db.execute(select(User).where(User.username == user.username))
        ).scalar_one_or_none()
    if legacy is None:
        legacy = User(
            username=user.username,
            password=user.password_hash,
            display_name=user.display_name,
            email=user.email,
            avatar_url=user.avatar_url,
            enabled=user.status == "active",
        )
        db.add(legacy)
        await db.flush()
    else:
        legacy.username = user.username
        legacy.password = user.password_hash
        legacy.display_name = user.display_name
        legacy.email = user.email
        legacy.avatar_url = user.avatar_url
        legacy.enabled = user.status == "active"

    if user.legacy_user_id != legacy.id:
        user.legacy_user_id = legacy.id

    return legacy


async def load_legacy_user(db: AsyncSession, principal: Principal) -> User:
    """Load the compatibility user without mutating either IAM or legacy tables."""
    legacy = None
    if principal.legacy_user_id is not None:
        legacy = (
            await db.execute(
                select(User)
                .options(noload(User.roles))
                .where(User.id == int(principal.legacy_user_id))
            )
        ).scalar_one_or_none()
    if legacy is None:
        legacy = (
            await db.execute(
                select(User)
                .options(noload(User.roles))
                .where(User.username == principal.username)
            )
        ).scalar_one_or_none()
    if legacy is None:
        raise ValueError("legacy user mapping missing")

    # Keep the mapping check without rewriting the compatibility row on every GET.
    if principal.legacy_user_id is not None and legacy.id != int(principal.legacy_user_id):
        raise ValueError("legacy user mapping mismatch")

    # These transient attributes are used by the legacy resource routers while
    # retaining their existing AsyncSession model signatures.
    legacy.iam_user_id = principal.user_id
    legacy.iam_tenant_id = principal.tenant_id
    legacy.iam_tenant_code = principal.tenant_code
    legacy.iam_role_codes = principal.role_codes
    legacy.iam_permissions = principal.permissions
    legacy.iam_denied_permissions = principal.denied_permissions
    legacy.iam_must_change_password = principal.must_change_password
    legacy.iam_session_id = principal.session_id
    legacy.iam_role_ids = principal.role_ids
    legacy.iam_current_roles = principal.role_codes
    legacy.iam_membership_type = principal.membership_type
    legacy.iam_principal = principal
    return legacy

