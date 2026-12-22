"""Coarse-grained portal bootstrap endpoints.

These endpoints reduce the first-load request fan-out while retaining the
existing resource APIs for integrations and lazy page loads.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.models import IAMTenant
from app.iam.service import get_memberships, permission_matches
from app.models.notification import Notification
from app.models.user import User
from app.routers.analytics import dashboard_stats
from app.routers.apps import list_my_apps
from app.routers.favorites import list_favorites
from app.routers.vms import list_my_vms
from app.security import get_current_user, resolve_avatar_url
from app.iam.dependencies import require_permission
from app.services.notifications import (
    INITIAL_PASSWORD_WARNING_ID,
    PASSWORD_WARNING_ID,
)


router = APIRouter(prefix="/portal", tags=["portal"])


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"


def _can(user: User, permission: str) -> bool:
    permissions = getattr(user, "iam_permissions", frozenset()) or frozenset()
    return any(permission_matches(item, permission) for item in permissions)


def _me_payload(user: User) -> dict:
    payload = getattr(user, "iam_principal", None)
    return {
        "id": int(user.id),
        "uid": int(getattr(user, "iam_user_id", 0) or 0),
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "avatar_url": resolve_avatar_url(user.avatar_url),
        "roles": list(getattr(user, "iam_current_roles", ()) or ()),
        "permissions": sorted(getattr(user, "iam_permissions", frozenset()) or frozenset()),
        "tenant_id": int(getattr(user, "iam_tenant_id", 0) or 0),
        "tenant_code": getattr(user, "iam_tenant_code", None),
        "membership_type": getattr(user, "iam_membership_type", None),
        "must_change_password": bool(
            getattr(payload, "must_change_password", False)
        ),
    }


async def _security_notices(db: AsyncSession, user: User) -> list[dict]:
    session_id = str(getattr(user, "iam_session_id", "") or "")
    if bool(getattr(getattr(user, "iam_principal", None), "must_change_password", False)):
        return [
            {
                "code": "PASSWORD_CHANGE_REQUIRED",
                "severity": "error",
                "title": "必须修改初始密码",
                "message": "修改后才能访问门户业务功能和其他关联系统。",
                "actionText": "立即修改",
                "actionHref": "/system/settings?force_password=1",
                "dismissible": False,
                "repeatRule": "always",
                "repeatKey": f"{session_id}:{INITIAL_PASSWORD_WARNING_ID}",
            }
        ]
    warning_id = (
        await db.execute(
            select(Notification.id).where(
                Notification.tenant_id == int(user.iam_tenant_id),
                Notification.username == user.username,
                Notification.id == PASSWORD_WARNING_ID,
                Notification.read_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if warning_id is None:
        return []
    return [
        {
            "code": "PASSWORD_TOO_SHORT",
            "severity": "warning",
            "title": "账号密码安全提醒",
            "message": "当前密码不足 8 位，请尽快修改为 8～24 位密码。",
            "actionText": "去修改",
            "actionHref": "/system/settings",
            "dismissible": True,
            "repeatRule": "once_per_login",
            "repeatKey": f"{session_id}:{PASSWORD_WARNING_ID}",
        }
    ]


async def _tenant_payload(db: AsyncSession, user: User) -> list[dict]:
    memberships = await get_memberships(db, int(user.iam_user_id))
    if not memberships:
        return []
    tenant_ids = [int(item.tenant_id) for item in memberships]
    tenants = (
        await db.execute(
            select(IAMTenant).where(
                IAMTenant.id.in_(tenant_ids),
                IAMTenant.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    tenant_map = {int(item.id): item for item in tenants}
    current_tenant_id = int(getattr(user, "iam_tenant_id", 0) or 0)
    return [
        {
            "tenant_id": int(item.tenant_id),
            "tenant_code": tenant_map[int(item.tenant_id)].code,
            "tenant_name": tenant_map[int(item.tenant_id)].name,
            "membership_type": item.membership_type,
            "is_default": bool(item.is_default),
            "is_current": int(item.tenant_id) == current_tenant_id,
            "status": item.status,
        }
        for item in memberships
        if int(item.tenant_id) in tenant_map
    ]


@router.get("/bootstrap")
async def bootstrap(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return shell data once per authenticated page bootstrap."""
    _set_no_store(response)
    apps = (
        await list_my_apps(current_user=current_user, db=db)
        if _can(current_user, "portal:app:read")
        else []
    )
    unread_count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.tenant_id == int(current_user.iam_tenant_id),
                Notification.username == current_user.username,
                Notification.read_at.is_(None),
            )
        )
    ).scalar_one()
    return {
        "me": _me_payload(current_user),
        "tenants": await _tenant_payload(db, current_user),
        "apps": apps,
        "unread_notifications": int(unread_count or 0),
        "security_notices": await _security_notices(db, current_user),
    }


@router.get("/password-change-context")
async def password_change_context(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Minimal authenticated context available while password replacement is required."""
    _set_no_store(response)
    must_change = bool(
        getattr(getattr(current_user, "iam_principal", None), "must_change_password", False)
    )
    return {
        "me": {
            "id": int(current_user.id),
            "uid": int(getattr(current_user, "iam_user_id", 0) or 0),
            "username": current_user.username,
            "display_name": current_user.display_name,
            "email": current_user.email,
            "roles": [],
            "permissions": [],
            "tenant_id": int(getattr(current_user, "iam_tenant_id", 0) or 0),
            "tenant_code": getattr(current_user, "iam_tenant_code", None),
            "membership_type": getattr(current_user, "iam_membership_type", None),
            "must_change_password": must_change,
        },
        "password_change_required": must_change,
        "redirect": (
            "/system/settings?force_password=1" if must_change else "/"
        ),
        "security_notices": await _security_notices(db, current_user),
    }


@router.get(
    "/dashboard",
    dependencies=[Depends(require_permission("portal:analytics:read"))],
)
async def portal_dashboard(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return dashboard collections and metrics in one coarse-grained request."""
    _set_no_store(response)
    favorites = await list_favorites(db=db, current_user=current_user)
    vms = (
        await list_my_vms(current_user=current_user, db=db)
        if _can(current_user, "portal:vm:read")
        else []
    )
    stats = await dashboard_stats(db=db, current_user=current_user)
    return {
        "favorites": favorites,
        "vms": vms,
        "stats": stats,
    }
