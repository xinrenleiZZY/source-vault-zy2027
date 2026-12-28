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
from app.models.analytics import VisitorEvent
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
    serialize_notification,
)


router = APIRouter(prefix="/portal", tags=["portal"])


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"


_WORKBENCH_PAGE_META: dict[str, tuple[str, str]] = {
    "/notifications": ("通知公告", "bell"),
    "/approval/pending": ("待我审批", "inbox"),
    "/approval/initiated": ("我发起的申请", "inbox"),
    "/approval/completed": ("已办事项", "inbox"),
    "/organization/join": ("加入组织", "organization"),
    "/organization/structure": ("组织架构", "organization"),
    "/app-center/apps": ("应用中心", "app"),
    "/app-center/vms": ("虚拟机列表", "vm"),
    "/app-center/resource-shares": ("共享管理", "share"),
    "/system/announcements": ("通知公告管理", "announcement"),
    "/system/audit": ("审计日志", "audit"),
    "/system/settings": ("个人设置", "settings"),
    "/dashboard/screen": ("可视化大屏", "screen"),
}


def _normalized_visit_path(raw: str | None) -> str:
    value = str(raw or "").split("?", 1)[0].strip()
    if not value.startswith("/"):
        return ""
    return value.rstrip("/") or "/"


async def _workbench_todos(db: AsyncSession, user: User) -> list[dict]:
    principal = getattr(user, "iam_principal", None)
    if principal is None:
        return []

    todos: list[dict] = []

    # 待当前账号处理的审批任务。
    if principal.has_permission("portal:approval:read"):
        from app.routers.approval_center import approval_items

        pending = await approval_items(
            tab="pending",
            principal=principal,
            db=db,
        )
        kind_labels = {
            "account_upgrade": "账户审批",
            "org_join": "组织审批",
            "tenant_join": "租户审批",
            "flow": "流程审批",
            "permission_import": "权限审批",
        }
        for item in pending.get("items") or []:
            kind = str(item.get("kind") or "flow")
            applicant = item.get("applicant_name")
            summary = item.get("summary")
            meta = " · ".join(
                value
                for value in (
                    f"申请人：{applicant}" if applicant else None,
                    str(summary) if summary else None,
                )
                if value
            )
            todos.append(
                {
                    "key": f"approval:{item.get('key') or item.get('id')}",
                    "kind": kind,
                    "tag": kind_labels.get(kind, "审批申请"),
                    "title": item.get("title") or "审批申请",
                    "summary": meta or "等待当前账号处理",
                    "status": item.get("status") or "pending",
                    "requested_at": item.get("requested_at"),
                    "href": "/approval/pending",
                    "action_required": True,
                }
            )

    # 员工账号需要在个人设置中确认人事档案。
    if principal.membership_type == "employee":
        from app.routers.employee_binding import employee_binding_status

        status = await employee_binding_status(
            db=db,
            current_user=user,
            principal=principal,
        )
        if (
            status.get("supported")
            and status.get("configured")
            and not status.get("bound")
        ):
            todos.append(
                {
                    "key": "employee-information-confirm",
                    "kind": "employee_confirm",
                    "tag": "信息确认",
                    "title": "确认员工信息",
                    "summary": "核验并绑定当前公司的人事档案",
                    "status": "action_required",
                    "requested_at": None,
                    "href": "/system/settings",
                    "action_required": True,
                }
            )

    # 尚未加入组织或存在待审批的加入申请。
    if principal.has_permission("iam:org:join:read"):
        from app.routers.approval_center import my_organizations

        organizations = await my_organizations(principal=principal, db=db)
        pending_requests = [
            item
            for item in (organizations.get("requests") or [])
            if item.get("status") == "pending"
        ]
        if pending_requests:
            latest = pending_requests[0]
            org_name = latest.get("org_name") or "组织"
            todos.append(
                {
                    "key": f"org-join-pending:{latest.get('id')}",
                    "kind": "org_join_submitted",
                    "tag": "加入组织",
                    "title": f"加入组织申请：{org_name}",
                    "summary": "等待组织管理员审批",
                    "status": "pending",
                    "requested_at": latest.get("requested_at"),
                    "href": "/approval/initiated",
                    "action_required": False,
                }
            )
        elif (
            not organizations.get("joined")
            and organizations.get("can_request")
            and organizations.get("items")
        ):
            todos.append(
                {
                    "key": "org-join-required",
                    "kind": "org_join",
                    "tag": "加入组织",
                    "title": "加入组织",
                    "summary": "选择所属部门并提交加入申请",
                    "status": "action_required",
                    "requested_at": None,
                    "href": "/organization/join",
                    "action_required": True,
                }
            )

    # 访客账号需要完成员工或供应商认证。
    if principal.membership_type == "guest":
        from app.iam.router import (
            account_upgrade_options,
            my_account_upgrade_requests,
        )

        options = await account_upgrade_options(principal=principal, db=db)
        requests_result = await my_account_upgrade_requests(
            principal=principal,
            db=db,
        )
        requests = list(requests_result.get("items") or [])
        pending_request = next(
            (item for item in requests if item.get("status") == "pending"),
            None,
        )
        if pending_request is not None:
            requested_type = pending_request.get("requested_membership_type")
            summary = (
                "员工认证"
                if requested_type == "employee"
                else "供应商认证"
                if requested_type == "supplier"
                else "身份认证"
            )
            todos.append(
                {
                    "key": f"account-upgrade-pending:{pending_request.get('id')}",
                    "kind": "account_upgrade_submitted",
                    "tag": "账户认证",
                    "title": "账户认证申请审核中",
                    "summary": f"{summary} · 等待审批",
                    "status": "pending",
                    "requested_at": pending_request.get("requested_at"),
                    "href": "/approval/initiated",
                    "action_required": False,
                }
            )
        elif options.get("can_request"):
            latest = requests[0] if requests else None
            rejected = latest and latest.get("status") == "rejected"
            todos.append(
                {
                    "key": "account-upgrade-required",
                    "kind": "account_upgrade",
                    "tag": "账户认证",
                    "title": (
                        "重新提交账户认证申请"
                        if rejected
                        else "完成账户认证"
                    ),
                    "summary": "访客账号需认证为员工或供应商",
                    "status": "action_required",
                    "requested_at": None,
                    "href": "/approval/initiated",
                    "action_required": True,
                }
            )

    todos.sort(
        key=lambda item: (
            0 if item.get("action_required") else 1,
            0 if item.get("requested_at") else 1,
        )
    )
    return todos


async def _workbench_recent_accesses(
    db: AsyncSession,
    user: User,
    apps: list[dict],
) -> list[dict]:
    tenant_id = int(getattr(user, "iam_tenant_id", 0) or 0)
    rows = list(
        (
            await db.execute(
                select(VisitorEvent)
                .where(
                    VisitorEvent.tenant_id == tenant_id,
                    VisitorEvent.user_id == int(user.id),
                    VisitorEvent.event_type.in_(("app", "page")),
                )
                .order_by(VisitorEvent.created_at.desc(), VisitorEvent.id.desc())
                .limit(240)
            )
        )
        .scalars()
        .all()
    )
    app_map = {int(item["id"]): item for item in apps}
    seen: set[str] = set()
    recent: list[dict] = []
    for event in rows:
        if event.event_type == "app":
            app = app_map.get(int(event.app_id or 0))
            if app is None:
                continue
            key = f"app:{int(app['id'])}"
            item = {
                "key": key,
                "kind": "app",
                "name": app["name"],
                "icon": app.get("icon") or "📦",
                "href": app.get("url") or "",
                "open_mode": app.get("open_mode") or "new_tab",
                "app_id": int(app["id"]),
                "last_accessed_at": event.created_at,
            }
        else:
            path = _normalized_visit_path(event.path)
            if path in {"/", "/dashboard", "/dashboard/home"}:
                continue
            meta = _WORKBENCH_PAGE_META.get(path)
            if meta is None:
                continue
            key = f"page:{path}"
            item = {
                "key": key,
                "kind": "page",
                "name": meta[0],
                "icon": meta[1],
                "href": path,
                "open_mode": "self",
                "app_id": None,
                "last_accessed_at": event.created_at,
            }
        if key in seen:
            continue
        seen.add(key)
        recent.append(item)
        if len(recent) >= 8:
            break
    return recent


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


@router.get("/workbench")
async def portal_workbench(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return the task-oriented workbench home without analytics permissions."""
    _set_no_store(response)
    tenant_id = int(getattr(current_user, "iam_tenant_id", 0) or 0)

    apps = (
        await list_my_apps(current_user=current_user, db=db)
        if _can(current_user, "portal:app:read")
        else []
    )
    favorites = (
        await list_favorites(db=db, current_user=current_user)
        if _can(current_user, "portal:app:read")
        else {"app_ids": [], "vm_ids": []}
    )
    app_map = {int(item["id"]): item for item in apps}
    favorite_app_ids = [
        int(value)
        for value in (favorites.get("app_ids") or [])
        if int(value) in app_map
    ]
    common_apps = [
        app_map[app_id]
        for app_id in favorite_app_ids[:8]
    ]

    announcements = list(
        (
            await db.execute(
                select(Notification)
                .where(
                    Notification.tenant_id == tenant_id,
                    Notification.username == current_user.username,
                    Notification.id.like("announcement-%"),
                )
                .order_by(Notification.created_at.desc())
                .limit(30)
            )
        )
        .scalars()
        .all()
    )
    unread_announcements = int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.tenant_id == tenant_id,
                    Notification.username == current_user.username,
                    Notification.id.like("announcement-%"),
                    Notification.read_at.is_(None),
                )
            )
        ).scalar_one()
        or 0
    )

    todos = await _workbench_todos(db, current_user)
    recent_accesses = await _workbench_recent_accesses(
        db,
        current_user,
        apps,
    )

    return {
        "stats": {
            "todos": len(todos),
            "unread_announcements": unread_announcements,
            "common_apps": len(favorite_app_ids),
            "recent_accesses": len(recent_accesses),
        },
        "announcements": [serialize_notification(item) for item in announcements],
        "common_apps": common_apps,
        "todos": todos[:10],
        "recent_accesses": recent_accesses,
    }
