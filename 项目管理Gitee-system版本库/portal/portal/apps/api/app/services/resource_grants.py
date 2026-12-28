"""Tenant-aware IAM resource grant helpers."""
from __future__ import annotations

from typing import Protocol

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import IAMResourceGrant, IAMRole
from app.models.app import App
from app.models.user import User
from app.models.vm import VirtualMachine
from app.services.resource_sharing import (
    active_shared_resource_ids,
    resource_access_scope,
)


class TenantResource(Protocol):
    id: int
    tenant_id: int
    enabled: bool


def current_tenant_id(user: User) -> int:
    value = getattr(user, "iam_tenant_id", None)
    if value is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "当前会话没有有效租户")
    return int(value)


def current_role_ids(user: User) -> set[int]:
    return {
        int(value)
        for value in (getattr(user, "iam_role_ids", ()) or ())
    }


def current_permissions(user: User) -> set[str]:
    return set(getattr(user, "iam_permissions", ()) or ())


def can_read_all(user: User, resource_type: str) -> bool:
    permissions = current_permissions(user)
    if "*" in permissions:
        return True
    if resource_type == "app":
        return "portal:app:read:all" in permissions
    return "portal:vm:read:all" in permissions


def can_manage_all_owned(user: User, resource_type: str) -> bool:
    permissions = current_permissions(user)
    code = (
        "portal:app:manage"
        if resource_type == "app"
        else "portal:vm:manage"
    )
    return "*" in permissions or code in permissions


async def visible_resource_ids(
    db: AsyncSession,
    user: User,
    resource_type: str,
) -> set[int]:
    tenant_id = current_tenant_id(user)
    model = App if resource_type == "app" else VirtualMachine
    shared_ids = await active_shared_resource_ids(
        db,
        tenant_id=tenant_id,
        resource_type=resource_type,
    )
    candidate_ids = set(
        (
            await db.execute(
                select(model.id).where(
                    model.enabled.is_(True),
                    (model.tenant_id == tenant_id)
                    | (model.id.in_(shared_ids) if shared_ids else False),
                )
            )
        ).scalars().all()
    )
    if can_read_all(user, resource_type):
        return candidate_ids

    role_ids = current_role_ids(user)
    allowed: set[int] = set()
    denied: set[int] = set()
    if role_ids:
        rows = list(
            (
                await db.execute(
                    select(
                        IAMResourceGrant.resource_id,
                        IAMResourceGrant.effect,
                    ).where(
                        IAMResourceGrant.tenant_id == tenant_id,
                        IAMResourceGrant.role_id.in_(role_ids),
                        IAMResourceGrant.resource_type == resource_type,
                        IAMResourceGrant.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        allowed = {int(row.resource_id) for row in rows if row.effect != "deny"}
        denied = {int(row.resource_id) for row in rows if row.effect == "deny"}

    # VM managers still need operational visibility for connection and
    # troubleshooting. App management is deliberately excluded: maintaining
    # an app registration must not grant business access or SSO eligibility.
    if resource_type != "app" and can_manage_all_owned(user, resource_type):
        owned_ids = set(
            (
                await db.execute(
                    select(model.id).where(
                        model.enabled.is_(True),
                        model.tenant_id == tenant_id,
                    )
                )
            ).scalars().all()
        )
        allowed.update(owned_ids)
    return (allowed - denied) & candidate_ids


async def can_access_resource(
    db: AsyncSession,
    user: User,
    resource: TenantResource,
) -> bool:
    if not resource.enabled:
        return False
    resource_type = "app" if isinstance(resource, App) else "vm"
    tenant_id = current_tenant_id(user)
    scope = await resource_access_scope(
        db,
        tenant_id=tenant_id,
        resource_type=resource_type,
        resource_id=int(resource.id),
        owner_tenant_id=int(resource.tenant_id),
    )
    if scope is None:
        return False
    return int(resource.id) in await visible_resource_ids(db, user, resource_type)


async def roles_for_resource(
    db: AsyncSession,
    tenant_id: int,
    resource_type: str,
    resource_id: int,
) -> list[IAMRole]:
    return list(
        (
            await db.execute(
                select(IAMRole)
                .join(IAMResourceGrant, IAMResourceGrant.role_id == IAMRole.id)
                .where(
                    IAMResourceGrant.tenant_id == tenant_id,
                    IAMRole.tenant_id == tenant_id,
                    IAMResourceGrant.resource_type == resource_type,
                    IAMResourceGrant.resource_id == resource_id,
                    IAMResourceGrant.effect == "allow",
                    IAMResourceGrant.deleted_at.is_(None),
                    IAMRole.deleted_at.is_(None),
                )
                .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
            )
        ).scalars().unique().all()
    )


async def set_resource_grants(
    db: AsyncSession,
    *,
    tenant_id: int,
    resource_type: str,
    resource_id: int,
    iam_role_ids: list[int],
    created_by: int | None,
) -> list[IAMRole]:
    unique_ids = set(iam_role_ids)
    roles: list[IAMRole] = []
    if unique_ids:
        roles = list(
            (
                await db.execute(
                    select(IAMRole).where(
                        IAMRole.id.in_(unique_ids),
                        IAMRole.tenant_id == tenant_id,
                        IAMRole.deleted_at.is_(None),
                    )
                )
            ).scalars().all()
        )
        if len(roles) != len(unique_ids):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "部分 IAM 角色不存在或不属于当前租户",
            )
    model = App if resource_type == "app" else VirtualMachine
    resource = (
        await db.execute(select(model).where(model.id == resource_id))
    ).scalar_one_or_none()
    if resource is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源不存在或无权配置")
    scope = await resource_access_scope(
        db,
        tenant_id=tenant_id,
        resource_type=resource_type,
        resource_id=resource_id,
        owner_tenant_id=int(resource.tenant_id),
    )
    if scope is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "资源未共享给当前租户或共享尚未接受",
        )

    await db.execute(
        delete(IAMResourceGrant).where(
            IAMResourceGrant.tenant_id == tenant_id,
            IAMResourceGrant.resource_type == resource_type,
            IAMResourceGrant.resource_id == resource_id,
        )
    )
    for role in roles:
        db.add(
            IAMResourceGrant(
                tenant_id=tenant_id,
                role_id=int(role.id),
                resource_type=resource_type,
                resource_id=resource_id,
                effect="allow",
                source="manual",
                created_by=created_by,
            )
        )
    await db.flush()
    return roles
