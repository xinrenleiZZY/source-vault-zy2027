"""Compatibility role API backed directly by IAM roles."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.dependencies import require_permission
from app.iam.models import IAMRole, IAMRoleInherit
from app.iam.service import Principal, write_audit
from app.schemas.role import RoleCreate, RoleResponse, RoleUpdate

router = APIRouter(prefix="/roles", tags=["roles"])


def _response(role: IAMRole) -> RoleResponse:
    return RoleResponse(
        id=int(role.id),
        legacy_role_id=int(role.legacy_role_id) if role.legacy_role_id else None,
        name=role.role_name,
        role_code=role.role_code,
        description=role.description,
        is_system=bool(role.is_system),
        created_at=role.created_at,
    )


@router.get("", response_model=list[RoleResponse])
async def list_roles(
    principal: Principal = Depends(require_permission("iam:role:read")),
    db: AsyncSession = Depends(get_db),
) -> list[RoleResponse]:
    rows = (
        await db.execute(
            select(IAMRole)
            .where(
                IAMRole.tenant_id == principal.tenant_id,
                IAMRole.deleted_at.is_(None),
            )
            .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).scalars().all()
    return [_response(role) for role in rows]


@router.post("", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(
    req: RoleCreate,
    principal: Principal = Depends(require_permission("iam:role:create")),
    db: AsyncSession = Depends(get_db),
) -> RoleResponse:
    name = req.name.strip()
    if not name:
        raise HTTPException(400, "角色名称不能为空")
    role_code = (req.role_code or name).strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", role_code):
        raise HTTPException(400, "角色编码必须以字母开头，只能包含字母、数字、下划线和中划线")
    exists = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == principal.tenant_id,
                ((IAMRole.role_name == name) | (IAMRole.role_code == role_code)),
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(409, f"角色名称或编码已存在")
    role = IAMRole(
        tenant_id=principal.tenant_id,
        role_code=role_code,
        role_name=name,
        role_type="custom",
        scope_level="tenant",
        status="enabled",
        description=req.description,
    )
    db.add(role)
    await db.flush()
    if role_code not in {"admin", "employee", "guest", "supplier", "executive"}:
        baseline = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.tenant_id == principal.tenant_id,
                    IAMRole.role_code == "employee",
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if baseline is not None:
            db.add(
                IAMRoleInherit(
                    tenant_id=principal.tenant_id,
                    role_id=role.id,
                    inherits_role_id=baseline.id,
                    include_permissions=True,
                    include_resources=False,
                    created_by=principal.user_id,
                    created_at=datetime.now(timezone.utc),
                )
            )
    await write_audit(db, principal, "iam", "role_create", "iam_role", str(role.id))
    await db.commit()
    return _response(role)


async def _find(db: AsyncSession, role_id: int, tenant_id: int) -> IAMRole:
    role = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == tenant_id,
                IAMRole.id == role_id,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if role is None:
        role = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.tenant_id == tenant_id,
                    IAMRole.legacy_role_id == role_id,
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
    if role is None:
        raise HTTPException(404, "角色不存在")
    return role


@router.put("/{role_id}", response_model=RoleResponse)
async def update_role(
    role_id: int,
    req: RoleUpdate,
    principal: Principal = Depends(require_permission("iam:role:update")),
    db: AsyncSession = Depends(get_db),
) -> RoleResponse:
    role = await _find(db, role_id, principal.tenant_id)
    if req.name is not None:
        role.role_name = req.name.strip()
    if req.description is not None:
        role.description = req.description
    await write_audit(db, principal, "iam", "role_update", "iam_role", str(role.id))
    await db.commit()
    return _response(role)


@router.delete("/{role_id}", status_code=status.HTTP_200_OK)
async def delete_role(
    role_id: int,
    principal: Principal = Depends(require_permission("iam:role:delete")),
    db: AsyncSession = Depends(get_db),
) -> None:
    role = await _find(db, role_id, principal.tenant_id)
    if role.is_system:
        raise HTTPException(400, "系统预设角色不可删除")
    from datetime import datetime, timezone

    role.deleted_at = datetime.now(timezone.utc)
    role.status = "disabled"
    await write_audit(db, principal, "iam", "role_delete", "iam_role", str(role.id))
    await db.commit()
