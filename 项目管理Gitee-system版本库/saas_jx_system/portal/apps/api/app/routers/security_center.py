"""Security policy and intervention-case management APIs."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.dependencies import require_permission
from app.iam.models import IAMSecurityCase
from app.iam.security_center import (
    clear_login_lock,
    ensure_security_policy,
    serialize_case,
    serialize_policy,
)
from app.iam.service import Principal, write_audit


router = APIRouter(prefix="/api/v1/iam/security", tags=["iam-security"])


class SecurityPolicyUpdate(BaseModel):
    enforce_initial_password: bool = True
    password_min_length: int = Field(ge=8, le=24)
    password_max_length: int = Field(ge=8, le=24)
    password_expire_days: int | None = Field(default=None, ge=1, le=3650)
    user_lock_failures: int = Field(ge=3, le=100)
    ip_lock_failures: int = Field(ge=5, le=500)
    user_lock_minutes: int = Field(ge=1, le=1440)
    ip_lock_minutes: int = Field(ge=1, le=1440)
    reminder_channels: list[Literal["banner", "inbox", "feishu"]] = Field(
        default_factory=lambda: ["banner", "inbox"]
    )


class SecurityCaseResolve(BaseModel):
    resolution: str = Field(min_length=2, max_length=1000)


class LoginLockUnlock(BaseModel):
    target_type: Literal["user", "ip"]
    target_value: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=2, max_length=1000)


async def _expire_cases(db: AsyncSession, tenant_id: int) -> None:
    now = datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(IAMSecurityCase).where(
                IAMSecurityCase.tenant_id == tenant_id,
                IAMSecurityCase.status == "open",
                IAMSecurityCase.expires_at.is_not(None),
                IAMSecurityCase.expires_at <= now,
            )
        )
    ).scalars().all()
    for row in rows:
        row.status = "expired"
        row.updated_at = now


@router.get("/policy")
async def get_policy(
    principal: Principal = Depends(require_permission("iam:security:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    policy = await ensure_security_policy(db, principal.tenant_id)
    await db.commit()
    return {"policy": serialize_policy(policy)}


@router.put("/policy")
async def update_policy(
    body: SecurityPolicyUpdate,
    principal: Principal = Depends(require_permission("iam:security:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if body.password_min_length > body.password_max_length:
        raise HTTPException(400, "密码最小长度不能大于最大长度")
    if not body.enforce_initial_password:
        raise HTTPException(400, "初始密码强制修改属于安全底线，不能关闭")
    if "banner" not in body.reminder_channels:
        raise HTTPException(400, "密码安全提醒至少必须启用门户横幅")
    policy = await ensure_security_policy(db, principal.tenant_id)
    before = serialize_policy(policy)
    policy.enforce_initial_password = True
    policy.password_min_length = body.password_min_length
    policy.password_max_length = body.password_max_length
    policy.password_expire_days = body.password_expire_days
    policy.user_lock_failures = body.user_lock_failures
    policy.ip_lock_failures = body.ip_lock_failures
    policy.user_lock_minutes = body.user_lock_minutes
    policy.ip_lock_minutes = body.ip_lock_minutes
    policy.reminder_channels = list(dict.fromkeys(body.reminder_channels))
    policy.updated_at = datetime.now(timezone.utc)
    policy.updated_by = int(principal.user_id)
    await write_audit(
        db,
        principal,
        "iam",
        "security_policy_update",
        "iam_security_policy",
        str(policy.id),
        before=before,
        after=serialize_policy(policy),
    )
    await db.commit()
    return {"policy": serialize_policy(policy)}


@router.get("/events")
async def list_events(
    status_filter: str = Query("", alias="status"),
    severity: str = Query(""),
    case_type: str = Query(""),
    query: str = Query("", max_length=200),
    limit: int = Query(100, ge=1, le=300),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(require_permission("iam:security:event:view")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _expire_cases(db, principal.tenant_id)
    tenant_filter = (
        or_(
            IAMSecurityCase.tenant_id == principal.tenant_id,
            and_(principal.is_platform_admin, IAMSecurityCase.tenant_id == 0),
        )
        if principal.is_platform_admin
        else IAMSecurityCase.tenant_id == principal.tenant_id
    )
    filters = [tenant_filter]
    if status_filter:
        filters.append(IAMSecurityCase.status == status_filter)
    if severity:
        filters.append(IAMSecurityCase.severity == severity)
    if case_type:
        filters.append(IAMSecurityCase.case_type == case_type)
    if query.strip():
        like = f"%{query.strip()}%"
        filters.append(
            or_(
                IAMSecurityCase.case_no.ilike(like),
                IAMSecurityCase.target_id.ilike(like),
                IAMSecurityCase.target_label.ilike(like),
                IAMSecurityCase.reason.ilike(like),
            )
        )
    rows = (
        await db.execute(
            select(IAMSecurityCase)
            .where(*filters)
            .order_by(IAMSecurityCase.occurred_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()
    await db.commit()
    return {
        "items": [serialize_case(item) for item in rows],
        "limit": limit,
        "offset": offset,
    }


@router.post("/events/{case_id}/resolve")
async def resolve_event(
    case_id: int,
    body: SecurityCaseResolve,
    principal: Principal = Depends(
        require_permission("iam:security:event:resolve")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    item = await db.get(IAMSecurityCase, case_id)
    if item is None or (
        int(item.tenant_id) != principal.tenant_id
        and not principal.is_platform_admin
    ):
        raise HTTPException(404, "安全事件不存在")
    now = datetime.now(timezone.utc)
    item.status = "resolved"
    item.resolved_at = now
    item.resolved_by = int(principal.user_id)
    item.resolution = body.resolution
    item.updated_at = now
    await write_audit(
        db,
        principal,
        "iam",
        "security_case_resolve",
        "iam_security_case",
        str(item.id),
        after={"resolution": body.resolution},
    )
    await db.commit()
    return {"item": serialize_case(item)}


@router.post("/locks/unlock")
async def unlock_login(
    body: LoginLockUnlock,
    principal: Principal = Depends(require_permission("iam:security:lock:unlock")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if body.target_type == "ip" and not principal.is_platform_admin:
        raise HTTPException(403, "只有平台管理员可以解除 IP 登录锁定")
    await clear_login_lock(body.target_type, body.target_value)
    now = datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(IAMSecurityCase).where(
                or_(
                    IAMSecurityCase.tenant_id == principal.tenant_id,
                    and_(
                        principal.is_platform_admin,
                        IAMSecurityCase.tenant_id == 0,
                    ),
                ),
                IAMSecurityCase.target_type == body.target_type,
                IAMSecurityCase.target_id == body.target_value,
                IAMSecurityCase.status == "open",
            )
        )
    ).scalars().all()
    for item in rows:
        item.status = "resolved"
        item.resolved_at = now
        item.resolved_by = int(principal.user_id)
        item.resolution = body.reason
        item.updated_at = now
    await write_audit(
        db,
        principal,
        "iam",
        "login_lock_unlock",
        body.target_type,
        body.target_value,
        after={"reason": body.reason, "resolved_cases": len(rows)},
    )
    await db.commit()
    return {"ok": True, "resolved_cases": len(rows)}
