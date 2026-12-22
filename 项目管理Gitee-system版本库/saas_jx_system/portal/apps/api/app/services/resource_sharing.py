"""Tenant-level resource sharing lifecycle and access helpers."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from fastapi import HTTPException, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_tenant_context
from app.iam.models import (
    IAMPermission,
    IAMRole,
    IAMRolePermission,
    IAMTenant,
    IAMUser,
    IAMUserRole,
    IAMUserTenant,
    IAMResourceGrant,
)
from app.models.analytics import VMConnectionSession
from app.models.app import App
from app.models.resource_share import PortalResourceShare
from app.models.vm import VirtualMachine
from app.services.notifications import now_ms, upsert_notification


OPEN_STATUSES = ("pending", "active")
ACTIVE_STATUSES = ("active",)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_deadline(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    if value <= _now():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "共享有效期必须晚于当前时间",
        )
    return value


async def _resource_model(db: AsyncSession, resource_type: str, resource_id: int):
    model = App if resource_type == "app" else VirtualMachine
    return (
        await db.execute(select(model).where(model.id == resource_id))
    ).scalar_one_or_none()


async def _resource_names(
    db: AsyncSession,
    resources: Iterable[PortalResourceShare],
) -> dict[tuple[str, int], str]:
    app_ids = {
        int(item.resource_id)
        for item in resources
        if item.resource_type == "app"
    }
    vm_ids = {
        int(item.resource_id)
        for item in resources
        if item.resource_type == "vm"
    }
    names: dict[tuple[str, int], str] = {}
    if app_ids:
        for row in (
            await db.execute(
                select(App.id, App.name).where(App.id.in_(app_ids))
            )
        ).all():
            names[("app", int(row[0]))] = str(row[1])
    if vm_ids:
        for row in (
            await db.execute(
                select(VirtualMachine.id, VirtualMachine.name).where(
                    VirtualMachine.id.in_(vm_ids)
                )
            )
        ).all():
            names[("vm", int(row[0]))] = str(row[1])
    return names


async def _tenant_names(
    db: AsyncSession,
    tenant_ids: set[int],
) -> dict[int, str]:
    if not tenant_ids:
        return {}
    rows = (
        await db.execute(
            select(IAMTenant.id, IAMTenant.name).where(
                IAMTenant.id.in_(tenant_ids),
                IAMTenant.deleted_at.is_(None),
            )
        )
    ).all()
    return {int(row[0]): str(row[1]) for row in rows}


async def serialize_shares(
    db: AsyncSession,
    shares: list[PortalResourceShare],
) -> list[dict]:
    names = await _resource_names(db, shares)
    tenant_names = await _tenant_names(
        db,
        {
            int(value)
            for item in shares
            for value in (item.owner_tenant_id, item.target_tenant_id)
        },
    )
    return [
        {
            "id": int(item.id),
            "resource_type": str(item.resource_type),
            "resource_id": int(item.resource_id),
            "resource_name": names.get(
                (str(item.resource_type), int(item.resource_id)),
                f"资源 #{item.resource_id}",
            ),
            "owner_tenant_id": int(item.owner_tenant_id),
            "owner_tenant_name": tenant_names.get(
                int(item.owner_tenant_id),
                f"租户 #{item.owner_tenant_id}",
            ),
            "target_tenant_id": int(item.target_tenant_id),
            "target_tenant_name": tenant_names.get(
                int(item.target_tenant_id),
                f"租户 #{item.target_tenant_id}",
            ),
            "status": str(item.status),
            "requested_by": (
                int(item.requested_by) if item.requested_by is not None else None
            ),
            "responded_by": (
                int(item.responded_by) if item.responded_by is not None else None
            ),
            "responded_at": item.responded_at,
            "expires_at": item.expires_at,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }
        for item in shares
    ]


async def _clear_target_access(
    db: AsyncSession,
    *,
    current_tenant_id: int,
    target_tenant_id: int,
    resource_type: str,
    resource_id: int,
) -> None:
    await set_tenant_context(db, target_tenant_id)
    await db.execute(
        delete(IAMResourceGrant).where(
            IAMResourceGrant.tenant_id == target_tenant_id,
            IAMResourceGrant.resource_type == resource_type,
            IAMResourceGrant.resource_id == resource_id,
        )
    )
    if resource_type == "vm":
        now = _now()
        await db.execute(
            update(VMConnectionSession)
            .where(
                VMConnectionSession.tenant_id == target_tenant_id,
                VMConnectionSession.vm_id == resource_id,
                VMConnectionSession.ended_at.is_(None),
            )
            .values(ended_at=now, end_reason="share_revoked")
        )
    await set_tenant_context(db, current_tenant_id)


async def expire_overdue_shares(
    db: AsyncSession,
    current_tenant_id: int,
) -> None:
    rows = list(
        (
            await db.execute(
                select(PortalResourceShare)
                .where(
                    PortalResourceShare.status == "active",
                    PortalResourceShare.expires_at.is_not(None),
                    PortalResourceShare.expires_at <= _now(),
                    or_(
                        PortalResourceShare.owner_tenant_id == current_tenant_id,
                        PortalResourceShare.target_tenant_id == current_tenant_id,
                    ),
                )
                .with_for_update()
            )
        ).scalars().all()
    )
    if not rows:
        return
    for item in rows:
        item.status = "expired"
        item.updated_at = _now()
    await db.flush()
    for item in rows:
        await _clear_target_access(
            db,
            current_tenant_id=current_tenant_id,
            target_tenant_id=int(item.target_tenant_id),
            resource_type=str(item.resource_type),
            resource_id=int(item.resource_id),
        )


async def list_shares(
    db: AsyncSession,
    *,
    current_tenant_id: int,
    direction: str,
    resource_types: set[str],
) -> list[dict]:
    if not resource_types:
        return []
    await expire_overdue_shares(db, current_tenant_id)
    query = select(PortalResourceShare).where(
        PortalResourceShare.resource_type.in_(resource_types)
    )
    if direction == "outgoing":
        query = query.where(
            PortalResourceShare.owner_tenant_id == current_tenant_id
        )
    else:
        query = query.where(
            PortalResourceShare.target_tenant_id == current_tenant_id
        )
    rows = list(
        (
            await db.execute(
                query.order_by(
                    PortalResourceShare.created_at.desc(),
                    PortalResourceShare.id.desc(),
                )
            )
        ).scalars().all()
    )
    serialized = await serialize_shares(db, rows)
    if direction == "incoming":
        pairs = {
            (str(item.resource_type), int(item.resource_id))
            for item in rows
            if item.status == "active"
        }
        grants = (
            await db.execute(
                select(
                    IAMResourceGrant.resource_type,
                    IAMResourceGrant.resource_id,
                    IAMResourceGrant.role_id,
                ).where(
                    IAMResourceGrant.tenant_id == current_tenant_id,
                    IAMResourceGrant.deleted_at.is_(None),
                    IAMResourceGrant.effect == "allow",
                )
            )
        ).all()
        role_map: dict[tuple[str, int], list[int]] = {}
        for resource_type, resource_id, role_id in grants:
            key = (str(resource_type), int(resource_id))
            if key in pairs:
                role_map.setdefault(key, []).append(int(role_id))
        for item in serialized:
            key = (str(item["resource_type"]), int(item["resource_id"]))
            item["local_role_ids"] = sorted(set(role_map.get(key, [])))
    return serialized


async def _eligible_notification_users(
    db: AsyncSession,
    tenant_id: int,
    permission_code: str,
) -> list[str]:
    rows = (
        await db.execute(
            select(IAMUser.username)
            .join(
                IAMUserTenant,
                IAMUserTenant.user_id == IAMUser.id,
            )
            .join(
                IAMUserRole,
                IAMUserRole.user_id == IAMUser.id,
            )
            .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
            .join(
                IAMRolePermission,
                IAMRolePermission.role_id == IAMRole.id,
            )
            .join(
                IAMPermission,
                IAMPermission.id == IAMRolePermission.permission_id,
            )
            .where(
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.tenant_id == tenant_id,
                IAMRole.status == "enabled",
                IAMRole.deleted_at.is_(None),
                IAMRolePermission.tenant_id == tenant_id,
                IAMRolePermission.effect == "allow",
                IAMRolePermission.deleted_at.is_(None),
                IAMPermission.code.in_([permission_code, "*"]),
                IAMPermission.status == "enabled",
                IAMPermission.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    return sorted({str(value) for value in rows})


async def _notify_pending_shares(
    db: AsyncSession,
    *,
    owner_tenant_id: int,
    owner_tenant_name: str,
    shares: list[tuple[PortalResourceShare, str]],
) -> None:
    for share, resource_name in shares:
        target_tenant = int(share.target_tenant_id)
        permission_code = f"portal:{share.resource_type}:grant"
        usernames = await _eligible_notification_users(
            db,
            target_tenant,
            permission_code,
        )
        if not usernames:
            continue
        await set_tenant_context(db, target_tenant)
        href = (
            "/app-center/manage-apps?share=incoming"
            if share.resource_type == "app"
            else "/app-center/manage-vms?share=incoming"
        )
        for username in usernames:
            await upsert_notification(
                db,
                target_tenant,
                username,
                {
                    "id": f"resource-share-{int(share.id)}",
                    "type": "info",
                    "title": "收到新的资源共享",
                    "description": (
                        f"租户“{owner_tenant_name}”分享了一个"
                        f"{'应用' if share.resource_type == 'app' else '虚拟机'}"
                        f"“{resource_name}”，请确认是否接受。"
                    ),
                    "href": href,
                    "createdAt": now_ms(),
                },
                reset_state=True,
            )
        await set_tenant_context(db, owner_tenant_id)


async def create_shares(
    db: AsyncSession,
    *,
    owner_tenant_id: int,
    requested_by: int,
    resource_type: str,
    resource_id: int,
    target_tenant_ids: list[int],
    expires_at: datetime | None,
) -> list[PortalResourceShare]:
    resource = await _resource_model(db, resource_type, resource_id)
    if resource is None or int(resource.tenant_id) != owner_tenant_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "资源不存在或不属于当前租户",
        )
    target_ids = list(dict.fromkeys(int(value) for value in target_tenant_ids))
    if not target_ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请选择至少一个接收租户")
    if owner_tenant_id in target_ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "不能共享给资源所属租户")
    target_rows = list(
        (
            await db.execute(
                select(IAMTenant).where(
                    IAMTenant.id.in_(target_ids),
                    IAMTenant.status == "active",
                    IAMTenant.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    if len(target_rows) != len(target_ids):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "部分接收租户不存在、已停用或已删除",
        )
    duplicate = (
        await db.execute(
            select(PortalResourceShare.id)
            .where(
                PortalResourceShare.resource_type == resource_type,
                PortalResourceShare.resource_id == resource_id,
                PortalResourceShare.target_tenant_id.in_(target_ids),
                PortalResourceShare.status.in_(OPEN_STATUSES),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "所选租户中存在待接受或已接受的共享，请勿重复发送",
        )
    deadline = _normalize_deadline(expires_at)
    shares: list[PortalResourceShare] = []
    for target_id in target_ids:
        share = PortalResourceShare(
            resource_type=resource_type,
            resource_id=resource_id,
            owner_tenant_id=owner_tenant_id,
            target_tenant_id=target_id,
            status="pending",
            requested_by=requested_by,
            expires_at=deadline,
        )
        db.add(share)
        shares.append(share)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "资源共享正在被处理，请刷新后重试",
        ) from exc
    owner_name = (
        await _tenant_names(db, {owner_tenant_id})
    ).get(owner_tenant_id, f"租户 #{owner_tenant_id}")
    await _notify_pending_shares(
        db,
        owner_tenant_id=owner_tenant_id,
        owner_tenant_name=owner_name,
        shares=[
            (item, str(resource.name))
            for item in shares
            if deadline is None or deadline > _now()
        ],
    )
    return shares


async def get_share(
    db: AsyncSession,
    share_id: int,
) -> PortalResourceShare:
    share = await db.get(PortalResourceShare, int(share_id))
    if share is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    return share


async def accept_share(
    db: AsyncSession,
    *,
    share_id: int,
    current_tenant_id: int,
    responded_by: int,
) -> PortalResourceShare:
    share = await get_share(db, share_id)
    if int(share.target_tenant_id) != current_tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    if share.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "该共享已处理，不能重复接受")
    if share.expires_at is not None and share.expires_at <= _now():
        share.status = "expired"
        share.updated_at = _now()
        await db.flush()
        raise HTTPException(status.HTTP_410_GONE, "该共享已过期")
    share.status = "active"
    share.responded_by = responded_by
    share.responded_at = _now()
    share.updated_at = _now()
    await db.flush()
    return share


async def reject_share(
    db: AsyncSession,
    *,
    share_id: int,
    current_tenant_id: int,
    responded_by: int,
) -> PortalResourceShare:
    share = await get_share(db, share_id)
    if int(share.target_tenant_id) != current_tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    if share.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "该共享已处理，不能拒绝")
    share.status = "rejected"
    share.responded_by = responded_by
    share.responded_at = _now()
    share.updated_at = _now()
    await db.flush()
    return share


async def revoke_share(
    db: AsyncSession,
    *,
    share_id: int,
    current_tenant_id: int,
    responded_by: int,
    by_owner: bool,
) -> PortalResourceShare:
    share = await get_share(db, share_id)
    if share.status not in OPEN_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, "该共享已经失效，不能重复撤销")
    if by_owner:
        if int(share.owner_tenant_id) != current_tenant_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
        share.status = "revoked_by_owner"
    else:
        if int(share.target_tenant_id) != current_tenant_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
        share.status = "revoked_by_target"
    share.responded_by = responded_by
    share.responded_at = _now()
    share.updated_at = _now()
    await db.flush()
    await _clear_target_access(
        db,
        current_tenant_id=current_tenant_id,
        target_tenant_id=int(share.target_tenant_id),
        resource_type=str(share.resource_type),
        resource_id=int(share.resource_id),
    )
    return share


async def active_shared_resource_ids(
    db: AsyncSession,
    *,
    tenant_id: int,
    resource_type: str,
) -> set[int]:
    rows = (
        await db.execute(
            select(PortalResourceShare.resource_id).where(
                PortalResourceShare.resource_type == resource_type,
                PortalResourceShare.target_tenant_id == tenant_id,
                PortalResourceShare.status == "active",
                or_(
                    PortalResourceShare.expires_at.is_(None),
                    PortalResourceShare.expires_at > _now(),
                ),
            )
        )
    ).scalars().all()
    return {int(value) for value in rows}


async def resource_access_scope(
    db: AsyncSession,
    *,
    tenant_id: int,
    resource_type: str,
    resource_id: int,
    owner_tenant_id: int,
) -> str | None:
    if owner_tenant_id == tenant_id:
        return "owned"
    shared = (
        await db.execute(
            select(PortalResourceShare.id)
            .where(
                PortalResourceShare.resource_type == resource_type,
                PortalResourceShare.resource_id == resource_id,
                PortalResourceShare.owner_tenant_id == owner_tenant_id,
                PortalResourceShare.target_tenant_id == tenant_id,
                PortalResourceShare.status == "active",
                or_(
                    PortalResourceShare.expires_at.is_(None),
                    PortalResourceShare.expires_at > _now(),
                ),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    return "shared" if shared is not None else None


async def purge_resource_sharing(
    db: AsyncSession,
    *,
    current_tenant_id: int,
    resource_type: str,
    resource_id: int,
) -> None:
    shares = list(
        (
            await db.execute(
                select(PortalResourceShare).where(
                    PortalResourceShare.resource_type == resource_type,
                    PortalResourceShare.resource_id == resource_id,
                )
            )
        ).scalars().all()
    )
    tenant_ids = {current_tenant_id}
    tenant_ids.update(int(item.target_tenant_id) for item in shares)
    for tenant_id in sorted(tenant_ids):
        await _clear_target_access(
            db,
            current_tenant_id=current_tenant_id,
            target_tenant_id=tenant_id,
            resource_type=resource_type,
            resource_id=resource_id,
        )
    if shares:
        await db.execute(
            delete(PortalResourceShare).where(
                PortalResourceShare.resource_type == resource_type,
                PortalResourceShare.resource_id == resource_id,
            )
        )
