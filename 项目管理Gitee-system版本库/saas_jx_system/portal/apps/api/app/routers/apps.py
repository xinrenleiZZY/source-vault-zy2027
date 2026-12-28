"""
应用管理路由：
    [登录即可]
    GET  /api/apps              当前用户可访问的应用列表（按角色过滤）

    [仅 admin]
    GET  /api/apps/all          全部应用（含禁用，管理用）
    POST /api/apps              注册应用
    PUT  /api/apps/{id}         修改应用
    DELETE /api/apps/{id}       删除应用
    PUT  /api/apps/{id}/roles   设置应用可见角色
"""
from __future__ import annotations

import logging
import mimetypes
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from app.database import get_db
from app.iam.models import IAMPermission, IAMRole, IAMTenant
from app.iam.service import write_audit
from app.models.app import App
from app.models.analytics import VisitorEvent
from app.models.user import User
from app.schemas.app import (
    AppCreate,
    AppResponse,
    AppRolesUpdate,
    AppUpdate,
    AppWithRolesResponse,
)
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services.resource_grants import (
    current_permissions,
    current_tenant_id,
    roles_for_resource,
    set_resource_grants,
    visible_resource_ids,
)
from app.services.resource_sharing import (
    purge_resource_sharing,
    resource_access_scope,
)
from app.services.app_health import (
    check_app_health,
    get_app_health_statuses,
)
from app.services.object_storage import (
    ObjectStorageError,
    get_object_storage_settings,
    upload_object,
)

router = APIRouter(
    prefix="/apps",
    tags=["apps"],
    dependencies=[Depends(require_permission("portal:app:read"))],
)

RESERVED_APP_CODES = {"iam", "portal"}
logger = logging.getLogger("portal-api.apps")
APP_ICON_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "app-icons"
APP_ICON_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_ICON_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_APP_ICON_SIZE = 2 * 1024 * 1024


def _validate_app_code(app_code: str | None) -> None:
    if not app_code:
        raise HTTPException(400, "应用编码不能为空")
    if app_code in RESERVED_APP_CODES:
        raise HTTPException(400, f"应用编码 {app_code} 为系统保留值")


def _reject_new_self_app_grants(
    current_user: User,
    roles: list[IAMRole],
    before_role_ids: set[int] | None = None,
) -> None:
    """Prevent app managers from granting their own roles business access."""
    principal = getattr(current_user, "iam_principal", None)
    permissions = current_permissions(current_user)
    if "*" in permissions or (
        principal is not None and bool(principal.is_platform_admin)
    ):
        return
    actor_role_ids = {
        int(value) for value in (getattr(current_user, "iam_role_ids", ()) or ())
    }
    requested_role_ids = {int(role.id) for role in roles}
    new_self_grants = requested_role_ids & actor_role_ids
    new_self_grants -= before_role_ids or set()
    if new_self_grants:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "应用管理员不能将自己的角色新增为目标应用的可见角色；"
            "如需访问业务系统，请由其他管理员授权",
        )


def _app_view(
    app: App,
    roles: list[IAMRole] | None = None,
    *,
    health: dict | None = None,
    last_accessed_at=None,
    owner_tenant_name: str | None = None,
    access_scope: str = "owned",
) -> dict:
    role_rows = roles or []
    health_row = health or {}
    return {
        "id": app.id,
        "tenant_id": int(app.tenant_id),
        "owner_tenant_id": int(app.tenant_id),
        "owner_tenant_name": owner_tenant_name,
        "access_scope": access_scope,
        "app_code": app.app_code,
        "name": app.name,
        "url": app.url,
        "icon": app.icon,
        "description": app.description,
        "category": app.category,
        "health_check_url": app.health_check_url,
        "health_check_enabled": bool(app.health_check_enabled),
        "health_status": str(health_row.get("status") or "unknown"),
        "health_latency_ms": health_row.get("latency_ms"),
        "health_http_status": health_row.get("http_status"),
        "health_checked_at": health_row.get("checked_at"),
        "health_error": health_row.get("error"),
        "last_accessed_at": last_accessed_at,
        "open_mode": app.open_mode,
        "sort_order": app.sort_order,
        "enabled": app.enabled,
        "created_at": app.created_at,
        "updated_at": app.updated_at,
        "roles": [
            {
                "id": int(role.id),
                "name": role.role_name,
                "role_code": role.role_code,
            }
            for role in role_rows
        ],
        "iam_role_ids": [int(role.id) for role in role_rows],
        "legacy_role_ids": [
            int(role.legacy_role_id)
            for role in role_rows
            if role.legacy_role_id
        ],
    }


async def _tenant_names(
    db: AsyncSession, tenant_ids: set[int]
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
    return {int(row.id): str(row.name) for row in rows}


def _app_audit_snapshot(app: App) -> dict:
    return {
        "id": int(app.id),
        "owner_tenant_id": int(app.tenant_id),
        "app_code": app.app_code,
        "name": app.name,
        "url": app.url,
        "icon": app.icon,
        "description": app.description,
        "category": app.category,
        "health_check_url": app.health_check_url,
        "health_check_enabled": bool(app.health_check_enabled),
        "open_mode": app.open_mode,
        "sort_order": int(app.sort_order or 0),
        "enabled": bool(app.enabled),
    }


def _role_audit_snapshot(roles: list[IAMRole]) -> list[dict]:
    return [
        {
            "id": int(role.id),
            "code": role.role_code,
            "name": role.role_name,
        }
        for role in roles
    ]


async def _resolve_roles(
    db: AsyncSession,
    *,
    tenant_id: int,
    iam_role_ids: list[int] | None,
    legacy_role_ids: list[int] | None,
) -> list[IAMRole]:
    if iam_role_ids is not None:
        ids = set(iam_role_ids)
        if not ids:
            return []
        rows = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.id.in_(ids),
                    IAMRole.tenant_id == tenant_id,
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        if len(rows) != len(ids):
            raise HTTPException(400, "部分 IAM 角色不存在或不属于当前租户")
        return list(rows)
    legacy_ids = set(legacy_role_ids or [])
    if not legacy_ids:
        return []
    rows = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.legacy_role_id.in_(legacy_ids),
                IAMRole.tenant_id == tenant_id,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    if len(rows) != len(legacy_ids):
        raise HTTPException(400, "部分旧角色不存在或无法映射到 IAM 角色")
    return list(rows)


# =============== 登录即可 ===============

@router.get("", response_model=list[AppResponse])
async def list_my_apps(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """
    返回当前登录用户可访问的应用：
      - 启用状态 enabled=True
      - 应用没有关联任何角色（对所有登录用户可见），或应用角色与当前用户角色存在交集
    按 sort_order asc, id asc 排序。
    """
    tenant_id = current_tenant_id(current_user)
    visible_ids = await visible_resource_ids(db, current_user, "app")
    rows = list(
        (
            await db.execute(
                select(App).options(noload(App.roles)).where(
                    App.enabled.is_(True),
                    App.id.in_(visible_ids) if visible_ids else False,
                )
            )
        ).scalars().unique().all()
    )
    app_ids = [int(app.id) for app in rows]
    health_statuses = await get_app_health_statuses(tenant_id, app_ids)
    access_rows = (
        await db.execute(
            select(
                VisitorEvent.app_id,
                func.max(VisitorEvent.created_at),
            )
            .where(
                VisitorEvent.tenant_id == tenant_id,
                VisitorEvent.user_id == int(current_user.id),
                VisitorEvent.event_type == "app",
                VisitorEvent.app_id.in_(app_ids),
            )
            .group_by(VisitorEvent.app_id)
        )
    ).all() if app_ids else []
    last_accessed = {
        int(row.app_id): row[1]
        for row in access_rows
        if row.app_id is not None
    }
    tenant_names = await _tenant_names(
        db, {int(app.tenant_id) for app in rows}
    )

    # 排序：sort_order 升序，同序 id 升序
    rows.sort(key=lambda a: (a.sort_order or 0, a.id))
    return [
        _app_view(
            item,
            health=health_statuses.get(int(item.id)),
            last_accessed_at=last_accessed.get(int(item.id)),
            owner_tenant_name=tenant_names.get(int(item.tenant_id)),
            access_scope=(
                "owned" if int(item.tenant_id) == tenant_id else "shared"
            ),
        )
        for item in rows
    ]


# =============== Admin only ===============

admin_router = APIRouter(
    prefix="/apps",
    tags=["apps-admin"],
)


@admin_router.get(
    "/all",
    response_model=list[AppWithRolesResponse],
    dependencies=[Depends(require_permission("portal:app:manage"))],
)
async def list_all_apps(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """管理员：全部应用（含禁用）。"""
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(
        select(App)
        .options(noload(App.roles))
        .where(App.tenant_id == tenant_id)
        .order_by(App.sort_order.asc(), App.id.asc())
    )
    apps = list(result.scalars().unique().all())
    health_statuses = await get_app_health_statuses(
        tenant_id, [int(app.id) for app in apps]
    )
    tenant_names = await _tenant_names(db, {tenant_id})
    return [
        _app_view(
            app,
            await roles_for_resource(db, tenant_id, "app", app.id),
            health=health_statuses.get(int(app.id)),
            owner_tenant_name=tenant_names.get(tenant_id),
            access_scope="owned",
        )
        for app in apps
    ]


@admin_router.post(
    "",
    response_model=AppWithRolesResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("portal:app:manage"))],
)
async def create_app(
    req: AppCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """注册新应用。"""
    tenant_id = current_tenant_id(current_user)
    _validate_app_code(req.app_code)
    dup = await db.execute(
        select(App).where(
            App.tenant_id == tenant_id,
            App.name == req.name,
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"应用名 '{req.name}' 已存在")

    app = App(
        tenant_id=tenant_id,
        app_code=req.app_code,
        name=req.name,
        url=req.url,
        icon=req.icon or "📦",
        description=req.description,
        category=req.category,
        health_check_url=req.health_check_url,
        health_check_enabled=req.health_check_enabled,
        open_mode=req.open_mode,
        sort_order=req.sort_order or 0,
        enabled=req.enabled,
    )
    db.add(app)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"应用编码 '{req.app_code}' 已被其他租户或应用使用",
        ) from exc
    await db.refresh(app)
    roles = await _resolve_roles(
        db,
        tenant_id=tenant_id,
        iam_role_ids=req.iam_role_ids,
        legacy_role_ids=req.role_ids,
    )
    _reject_new_self_app_grants(current_user, roles)
    await set_resource_grants(
        db,
        tenant_id=tenant_id,
        resource_type="app",
        resource_id=app.id,
        iam_role_ids=[int(role.id) for role in roles],
        created_by=int(current_user.iam_user_id),
    )
    await write_audit(
        db,
        current_user,
        "portal",
        "app_create",
        "app",
        str(app.id),
        after={
            "app": _app_audit_snapshot(app),
            "roles": _role_audit_snapshot(roles),
        },
    )
    await db.commit()
    tenant_names = await _tenant_names(db, {tenant_id})
    return _app_view(
        app,
        roles,
        owner_tenant_name=tenant_names.get(tenant_id),
        access_scope="owned",
    )


@admin_router.post(
    "/{app_id}/health-check",
    dependencies=[Depends(require_permission("portal:app:manage"))],
)
async def check_registered_app_health(
    app_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(App).where(App.id == app_id))
    app = result.scalar_one_or_none()
    if app is None or int(app.tenant_id) != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在")
    return await check_app_health(db, app)


@admin_router.post(
    "/{app_id}/icon",
    dependencies=[Depends(require_permission("portal:app:manage"))],
)
async def upload_app_icon(
    app_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upload an application icon to OSS and persist its browser-accessible URL."""
    tenant_id = current_tenant_id(current_user)
    app = (
        await db.execute(
            select(App).where(
                App.id == app_id,
                App.tenant_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在")

    ext = Path(file.filename or ".png").suffix.lower()
    if ext not in ALLOWED_ICON_EXTENSIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "不支持的图标格式，仅允许 PNG、JPG、GIF、WebP",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "图标文件不能为空")
    if len(content) > MAX_APP_ICON_SIZE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "图标文件不能超过 2MB")

    filename = f"{tenant_id}_{app_id}_{uuid.uuid4().hex[:8]}{ext}"
    settings = get_object_storage_settings()
    if settings.write_enabled:
        key = f"{settings.app_icon_prefix}/{tenant_id}/{app_id}/{filename}"
        try:
            stored = await upload_object(
                key=key,
                content=content,
                content_type=(
                    file.content_type
                    or mimetypes.guess_type(filename)[0]
                    or "application/octet-stream"
                ),
                filename=filename,
                metadata={
                    "source": "portal",
                    "tenant_id": str(tenant_id),
                    "app_id": str(app_id),
                },
            )
        except ObjectStorageError as exc:
            logger.error("app icon object storage upload failed: %s", exc)
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "图标存储服务暂时不可用，请稍后重试",
            ) from exc
        icon_url = str(stored.get("public_url") or stored["url"])
    else:
        (APP_ICON_DIR / filename).write_bytes(content)
        icon_url = f"/static/app-icons/{filename}"

    before = _app_audit_snapshot(app)
    app.icon = icon_url
    await write_audit(
        db,
        current_user,
        "portal",
        "app_icon_upload",
        "app",
        str(app.id),
        before={"icon": before["icon"]},
        after={"icon": app.icon},
    )
    await db.commit()
    return {"icon": icon_url}


@admin_router.put(
    "/{app_id}",
    response_model=AppWithRolesResponse,
    dependencies=[Depends(require_permission("portal:app:manage"))],
)
async def update_app(
    app_id: int,
    req: AppUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(App).where(App.id == app_id))
    app = result.scalar_one_or_none()
    if app is None or int(app.tenant_id) != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在")

    before = _app_audit_snapshot(app)
    data = req.model_dump(exclude_unset=True)
    if "app_code" in data:
        new_code = data["app_code"]
        _validate_app_code(new_code)
        if new_code != app.app_code:
            code_dup = (
                await db.execute(
                    select(App.id).where(
                        func.lower(App.app_code) == new_code,
                        App.id != app.id,
                    )
                )
            ).scalar_one_or_none()
            if code_dup is not None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"应用编码 '{new_code}' 已被其他应用使用",
                )
            if app.app_code:
                permission_exists = (
                    await db.execute(
                        select(IAMPermission.id).where(
                            IAMPermission.module_code == app.app_code,
                            IAMPermission.deleted_at.is_(None),
                        ).limit(1)
                    )
                ).scalar_one_or_none()
                if permission_exists is not None:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        "该应用已有权限点，应用编码不可修改",
                    )
    if "name" in data and data["name"] != app.name:
        dup = await db.execute(
            select(App).where(
                App.tenant_id == tenant_id,
                App.name == data["name"],
                App.id != app.id,
            )
        )
        if dup.scalar_one_or_none() is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "应用名已存在")
    for k, v in data.items():
        setattr(app, k, v)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "应用编码已被其他租户或应用使用",
        ) from exc
    await db.refresh(app)
    await write_audit(
        db,
        current_user,
        "portal",
        "app_update",
        "app",
        str(app.id),
        before=before,
        after=_app_audit_snapshot(app),
    )
    await db.commit()
    tenant_names = await _tenant_names(db, {tenant_id})
    return _app_view(
        app,
        await roles_for_resource(db, tenant_id, "app", app.id),
        owner_tenant_name=tenant_names.get(tenant_id),
        access_scope="owned",
    )


@admin_router.put("/{app_id}/roles", response_model=AppWithRolesResponse)
async def set_app_roles(
    app_id: int,
    req: AppRolesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(App).where(App.id == app_id))
    app = result.scalar_one_or_none()
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在")
    scope = await resource_access_scope(
        db,
        tenant_id=tenant_id,
        resource_type="app",
        resource_id=int(app.id),
        owner_tenant_id=int(app.tenant_id),
    )
    if scope is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在或未共享给当前租户")
    required = "portal:app:manage" if scope == "owned" else "portal:app:grant"
    permissions = current_permissions(current_user)
    if "*" not in permissions and required not in permissions:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"权限不足：需要 {required}")
    before_roles = await roles_for_resource(db, tenant_id, "app", app.id)

    roles = await _resolve_roles(
        db,
        tenant_id=tenant_id,
        iam_role_ids=req.iam_role_ids,
        legacy_role_ids=req.role_ids,
    )
    _reject_new_self_app_grants(
        current_user,
        roles,
        before_role_ids={int(role.id) for role in before_roles},
    )
    await set_resource_grants(
        db,
        tenant_id=tenant_id,
        resource_type="app",
        resource_id=app.id,
        iam_role_ids=[int(role.id) for role in roles],
        created_by=int(current_user.iam_user_id),
    )
    await write_audit(
        db,
        current_user,
        "portal",
        "app_roles_update",
        "app",
        str(app.id),
        before={
            "access_scope": str(scope),
            "roles": _role_audit_snapshot(before_roles),
        },
        after={
            "access_scope": str(scope),
            "roles": _role_audit_snapshot(roles),
        },
    )
    await db.commit()
    return _app_view(
        app,
        roles,
        access_scope=str(scope),
    )


@admin_router.delete(
    "/{app_id}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_permission("portal:app:manage"))],
)
async def delete_app(
    app_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    tenant_id = current_tenant_id(current_user)
    result = await db.execute(select(App).where(App.id == app_id))
    app = result.scalar_one_or_none()
    if app is None or int(app.tenant_id) != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "应用不存在")
    if app.app_code:
        permission_exists = (
            await db.execute(
                select(IAMPermission.id).where(
                    IAMPermission.module_code == app.app_code,
                    IAMPermission.deleted_at.is_(None),
                ).limit(1)
            )
        ).scalar_one_or_none()
        if permission_exists is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "该应用已有关联权限点，不能删除；请先停用应用",
            )
    await purge_resource_sharing(
        db,
        current_tenant_id=tenant_id,
        resource_type="app",
        resource_id=int(app.id),
    )
    await write_audit(
        db,
        current_user,
        "portal",
        "app_delete",
        "app",
        str(app.id),
        before=_app_audit_snapshot(app),
    )
    await db.delete(app)
    await db.commit()


# 将 admin_router 的路由并入主 router（保持相同 prefix）
for route in admin_router.routes:
    router.routes.append(route)  # type: ignore[attr-defined]
