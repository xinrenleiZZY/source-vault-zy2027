"""用户应用/虚拟机收藏。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.analytics import Favorite
from app.models.app import App
from app.models.user import User
from app.models.vm import VirtualMachine
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services.resource_grants import (
    can_access_resource,
    current_tenant_id,
    visible_resource_ids,
)

router = APIRouter(
    prefix="/favorites",
    tags=["favorites"],
    dependencies=[Depends(require_permission("portal:app:read"))],
)


async def _load_resource(
    db: AsyncSession,
    resource_type: str,
    resource_id: int,
    current_user: User,
):
    if resource_type == "app":
        resource = (
            await db.execute(select(App).where(App.id == resource_id))
        ).scalar_one_or_none()
    elif resource_type == "vm":
        resource = (
            await db.execute(
                select(VirtualMachine).where(VirtualMachine.id == resource_id)
            )
        ).scalar_one_or_none()
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "收藏类型仅支持 app / vm")

    if resource is None or not await can_access_resource(
        db, current_user, resource
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "资源不存在或无权访问")
    return resource


@router.get("")
async def list_favorites(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """返回收藏 ID，按收藏时间倒序；同时清除不再可访问的历史收藏。"""
    tenant_id = current_tenant_id(current_user)
    rows = list(
        (
            await db.execute(
                select(Favorite)
                .where(
                    Favorite.tenant_id == tenant_id,
                    Favorite.user_id == current_user.id,
                )
                .order_by(Favorite.created_at.desc(), Favorite.id.desc())
            )
        )
        .scalars()
        .all()
    )

    visible_apps = await visible_resource_ids(db, current_user, "app")
    visible_vms = await visible_resource_ids(db, current_user, "vm")
    app_ids: list[int] = []
    vm_ids: list[int] = []
    stale_ids: list[int] = []
    for row in rows:
        if row.resource_type == "app":
            visible = int(row.resource_id) in visible_apps
        elif row.resource_type == "vm":
            visible = int(row.resource_id) in visible_vms
        else:
            visible = False
        if not visible:
            stale_ids.append(row.id)
            continue
        if row.resource_type == "app":
            app_ids.append(row.resource_id)
        else:
            vm_ids.append(row.resource_id)

    if stale_ids:
        await db.execute(delete(Favorite).where(Favorite.id.in_(stale_ids)))
        await db.commit()

    return {"app_ids": app_ids, "vm_ids": vm_ids}


@router.post("/{resource_type}/{resource_id}/toggle")
async def toggle_favorite(
    resource_type: str,
    resource_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """幂等切换收藏状态。"""
    tenant_id = current_tenant_id(current_user)
    await _load_resource(db, resource_type, resource_id, current_user)
    existing = (
        await db.execute(
            select(Favorite).where(
                Favorite.tenant_id == tenant_id,
                Favorite.user_id == current_user.id,
                Favorite.resource_type == resource_type,
                Favorite.resource_id == resource_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        favorite = False
    else:
        db.add(
            Favorite(
                tenant_id=tenant_id,
                user_id=current_user.id,
                resource_type=resource_type,
                resource_id=resource_id,
            )
        )
        favorite = True
    await db.commit()
    return {"favorite": favorite, "resource_type": resource_type, "resource_id": resource_id}
