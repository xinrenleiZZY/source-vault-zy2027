"""Explicit cross-tenant application and VM sharing endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.dependencies import get_principal
from app.iam.models import IAMResourceGrant, IAMRole, IAMTenant
from app.iam.service import Principal, write_audit
from app.models.app import App
from app.models.vm import VirtualMachine
from app.schemas.resource_share import (
    ResourceShareCreate,
    ResourceShareRolesUpdate,
    ResourceShareResponse,
)
from app.services.resource_grants import set_resource_grants
from app.services.resource_sharing import (
    accept_share,
    create_shares,
    get_share,
    list_shares,
    reject_share,
    revoke_share,
    serialize_shares,
)


router = APIRouter(prefix="/resource-shares", tags=["resource-shares"])


def _has_permission(principal: Principal, code: str) -> bool:
    return principal.has_permission(code) or principal.is_platform_admin


def _require_permission(principal: Principal, code: str) -> None:
    if not _has_permission(principal, code):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"权限不足：需要 {code}",
        )


def _allowed_share_types(principal: Principal) -> set[str]:
    return {
        resource_type
        for resource_type in ("app", "vm")
        if _has_permission(principal, f"portal:{resource_type}:share")
    }


def _allowed_grant_types(principal: Principal) -> set[str]:
    return {
        resource_type
        for resource_type in ("app", "vm")
        if _has_permission(principal, f"portal:{resource_type}:grant")
    }


def _action(resource_type: str, action: str) -> str:
    return f"{resource_type}_{action}"


@router.get("/target-tenants")
async def share_target_tenants(
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    if not _allowed_share_types(principal):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
    rows = (
        await db.execute(
            select(IAMTenant.id, IAMTenant.code, IAMTenant.name)
            .where(
                IAMTenant.id != int(principal.tenant_id),
                IAMTenant.status == "active",
                IAMTenant.deleted_at.is_(None),
            )
            .order_by(IAMTenant.name.asc(), IAMTenant.id.asc())
        )
    ).all()
    return [
        {"id": int(row.id), "code": str(row.code), "name": str(row.name)}
        for row in rows
    ]


@router.get("/local-roles")
async def share_local_roles(
    resource_type: str = Query(..., pattern="^(app|vm)$"),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    if (
        not _has_permission(
            principal,
            f"portal:{resource_type}:grant",
        )
        and not _has_permission(
            principal,
            f"portal:{resource_type}:manage",
        )
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
    rows = (
        await db.execute(
            select(IAMRole)
            .where(
                IAMRole.tenant_id == int(principal.tenant_id),
                IAMRole.status == "enabled",
                IAMRole.deleted_at.is_(None),
            )
            .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).scalars().all()
    return [
        {
            "id": int(row.id),
            "name": str(row.role_name),
            "role_code": str(row.role_code),
            "is_system": bool(row.is_system),
        }
        for row in rows
    ]


@router.get("/outgoing", response_model=list[ResourceShareResponse])
async def outgoing_shares(
    resource_type: str | None = Query(None, pattern="^(app|vm)$"),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    allowed = _allowed_share_types(principal)
    if resource_type:
        if resource_type not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
        allowed = {resource_type}
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
    return await list_shares(
        db,
        current_tenant_id=int(principal.tenant_id),
        direction="outgoing",
        resource_types=allowed,
    )


@router.get("/incoming", response_model=list[ResourceShareResponse])
async def incoming_shares(
    resource_type: str | None = Query(None, pattern="^(app|vm)$"),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    allowed = _allowed_grant_types(principal)
    if resource_type:
        if resource_type not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
        allowed = {resource_type}
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
    return await list_shares(
        db,
        current_tenant_id=int(principal.tenant_id),
        direction="incoming",
        resource_types=allowed,
    )


@router.post(
    "",
    response_model=list[ResourceShareResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_resource_shares(
    req: ResourceShareCreate,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    _require_permission(principal, f"portal:{req.resource_type}:share")
    model = App if req.resource_type == "app" else VirtualMachine
    resource = (
        await db.execute(select(model).where(model.id == req.resource_id))
    ).scalar_one_or_none()
    if resource is None or int(resource.tenant_id) != int(principal.tenant_id):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "资源不存在或不属于当前租户",
        )
    shares = await create_shares(
        db,
        owner_tenant_id=int(principal.tenant_id),
        requested_by=int(principal.user_id),
        resource_type=req.resource_type,
        resource_id=req.resource_id,
        target_tenant_ids=req.target_tenant_ids,
        expires_at=req.expires_at,
    )
    await write_audit(
        db,
        principal,
        "portal",
        _action(req.resource_type, "share_request"),
        req.resource_type,
        str(req.resource_id),
        after={
            "resource_name": str(resource.name),
            "share_ids": [int(item.id) for item in shares],
            "target_tenant_ids": sorted(
                {int(item.target_tenant_id) for item in shares}
            ),
            "expires_at": (
                req.expires_at.isoformat() if req.expires_at else None
            ),
        },
    )
    await db.commit()
    return await serialize_shares(db, shares)
@router.post("/{share_id}/accept")
async def accept_resource_share(
    share_id: int,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current = await get_share(db, share_id)
    if int(current.target_tenant_id) != int(principal.tenant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    _require_permission(principal, f"portal:{current.resource_type}:grant")
    share = await accept_share(
        db,
        share_id=share_id,
        current_tenant_id=int(principal.tenant_id),
        responded_by=int(principal.user_id),
    )
    await write_audit(
        db,
        principal,
        "portal",
        _action(str(share.resource_type), "share_accept"),
        share.resource_type,
        str(share.resource_id),
        after={"share_id": int(share.id), "status": "active"},
    )
    await db.commit()
    return {
        "ok": True,
        "share_id": int(share.id),
        "status": "active",
    }


@router.post("/{share_id}/reject")
async def reject_resource_share(
    share_id: int,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current = await get_share(db, share_id)
    if int(current.target_tenant_id) != int(principal.tenant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    _require_permission(principal, f"portal:{current.resource_type}:grant")
    share = await reject_share(
        db,
        share_id=share_id,
        current_tenant_id=int(principal.tenant_id),
        responded_by=int(principal.user_id),
    )
    await write_audit(
        db,
        principal,
        "portal",
        _action(str(share.resource_type), "share_reject"),
        share.resource_type,
        str(share.resource_id),
        after={"share_id": int(share.id), "status": "rejected"},
    )
    await db.commit()
    return {
        "ok": True,
        "share_id": int(share.id),
        "status": "rejected",
    }


@router.post("/{share_id}/revoke")
async def revoke_resource_share(
    share_id: int,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    current = await get_share(db, share_id)
    by_owner = int(current.owner_tenant_id) == int(principal.tenant_id)
    by_target = int(current.target_tenant_id) == int(principal.tenant_id)
    if not by_owner and not by_target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    _require_permission(
        principal,
        (
            f"portal:{current.resource_type}:share"
            if by_owner
            else f"portal:{current.resource_type}:grant"
        ),
    )
    share = await revoke_share(
        db,
        share_id=share_id,
        current_tenant_id=int(principal.tenant_id),
        responded_by=int(principal.user_id),
        by_owner=by_owner,
    )
    await write_audit(
        db,
        principal,
        "portal",
        _action(str(share.resource_type), "share_revoke"),
        share.resource_type,
        str(share.resource_id),
        after={
            "share_id": int(share.id),
            "status": str(share.status),
            "revoked_by_owner": by_owner,
        },
    )
    await db.commit()
    return {
        "ok": True,
        "share_id": int(share.id),
        "status": str(share.status),
    }


@router.put("/{share_id}/roles")
async def set_shared_resource_roles(
    share_id: int,
    req: ResourceShareRolesUpdate,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    share = await get_share(db, share_id)
    if int(share.target_tenant_id) != int(principal.tenant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源共享记录不存在")
    if share.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "只有已接受的共享可以配置角色")
    _require_permission(principal, f"portal:{share.resource_type}:grant")
    role_ids = sorted({int(value) for value in req.iam_role_ids})
    roles = []
    if role_ids:
        roles = list(
            (
                await db.execute(
                    select(IAMRole).where(
                        IAMRole.id.in_(role_ids),
                        IAMRole.tenant_id == int(principal.tenant_id),
                        IAMRole.status == "enabled",
                        IAMRole.deleted_at.is_(None),
                    )
                )
            ).scalars().all()
        )
        if len(roles) != len(role_ids):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "部分角色不存在或不属于当前租户",
            )
    before_role_ids = sorted(
        {
            int(value)
            for value in (
                await db.execute(
                    select(IAMResourceGrant.role_id).where(
                        IAMResourceGrant.tenant_id == int(principal.tenant_id),
                        IAMResourceGrant.resource_type == share.resource_type,
                        IAMResourceGrant.resource_id == share.resource_id,
                        IAMResourceGrant.deleted_at.is_(None),
                        IAMResourceGrant.effect == "allow",
                    )
                )
            ).scalars().all()
        }
    )
    await set_resource_grants(
        db,
        tenant_id=int(principal.tenant_id),
        resource_type=str(share.resource_type),
        resource_id=int(share.resource_id),
        iam_role_ids=role_ids,
        created_by=int(principal.user_id),
    )
    await write_audit(
        db,
        principal,
        "portal",
        f"{share.resource_type}_roles_update",
        str(share.resource_type),
        str(share.resource_id),
        before={"share_id": int(share.id), "role_ids": before_role_ids},
        after={"share_id": int(share.id), "role_ids": role_ids},
    )
    await db.commit()
    return {
        "ok": True,
        "share_id": int(share.id),
        "iam_role_ids": role_ids,
    }
