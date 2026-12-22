"""Controlled one-time administrator bootstrap.

Run only after Alembic migrations:
    BOOTSTRAP_ADMIN_PASSWORD='...' python -m app.iam.bootstrap
"""
from __future__ import annotations

import asyncio
import os
import sys

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.iam.legacy import sync_user_and_roles
from app.iam.models import IAMRole, IAMUser, IAMUserRole, IAMUserTenant
from app.iam.service import hash_password


async def main() -> int:
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    username = os.getenv("BOOTSTRAP_ADMIN_USERNAME", "admin").strip() or "admin"
    async with AsyncSessionLocal() as db:
        admin_role = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.tenant_id == 1,
                    IAMRole.role_code == "admin",
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if admin_role is None:
            print("admin role missing; run alembic upgrade head first", file=sys.stderr)
            return 2
        valid_admin = (
            await db.execute(
                select(IAMUser.id)
                .join(IAMUserRole, IAMUserRole.user_id == IAMUser.id)
                .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
                .where(
                    IAMRole.id == admin_role.id,
                    IAMUserRole.role_id == admin_role.id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                    IAMUserTenant.tenant_id == 1,
                    IAMUserTenant.status == "active",
                    IAMUserTenant.deleted_at.is_(None),
                    IAMUser.status == "active",
                    IAMUser.deleted_at.is_(None),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if valid_admin:
            print("valid administrator already exists; bootstrap skipped")
            return 0
        partial = (
            await db.execute(
                select(IAMUserRole.id)
                .where(
                    IAMUserRole.role_id == admin_role.id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if partial:
            print("admin role exists but has no valid account/membership; repair manually", file=sys.stderr)
            return 3
        if len(password) < 12:
            print("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters", file=sys.stderr)
            return 4
        user = IAMUser(
            tenant_id=0,
            username=username[:64],
            display_name="系统管理员",
            user_type="system",
            status="active",
            password_hash=hash_password(password),
            password_alg="bcrypt",
            must_change_password=True,
        )
        db.add(user)
        await db.flush()
        db.add(
            IAMUserTenant(
                tenant_id=1,
                user_id=user.id,
                is_default=True,
                perm_version=1,
                status="active",
                source="manual",
                remark="受控管理员引导",
            )
        )
        await db.flush()
        db.add(
            IAMUserRole(
                tenant_id=1,
                user_id=user.id,
                role_id=admin_role.id,
                grant_source="manual",
                status="active",
                grant_reason="受控管理员引导",
            )
        )
        await db.flush()
        await sync_user_and_roles(db, user)
        await db.commit()
        print(f"bootstrap administrator created: {user.username}")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

