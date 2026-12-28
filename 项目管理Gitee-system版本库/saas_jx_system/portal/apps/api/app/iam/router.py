"""Versioned phase-1 IAM API and management surface."""
from __future__ import annotations

import secrets
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.responses import JSONResponse
from sqlalchemy import case, delete, false, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.database import get_db
from app.iam.crypto import create_access_token, jwks
from app.iam.cookies import clear_auth_cookies, set_auth_cookies
from app.iam.dependencies import get_principal, require_internal_token, require_permission
from app.iam.data_scope import resolve_data_scope, resolve_object_permissions
from app.iam.legacy import load_legacy_user, sync_user_and_roles
from app.iam.permission_import import parse_permission_manifest
from app.iam.models import (
    IAMAccountUpgradeRequest,
    IAMAuditLog,
    IAMLoginLog,
    IAMObjectGrant,
    IAMOrg,
    IAMPermission,
    IAMPermissionImportExemption,
    IAMRefreshToken,
    IAMRole,
    IAMRoleDataScope,
    IAMRoleInherit,
    IAMRolePermission,
    IAMTenant,
    IAMUser,
    IAMUserDataScope,
    IAMUserOrg,
    IAMUserRole,
    IAMUserSession,
    IAMUserTenant,
)
from app.iam.schemas import (
    AccountUpgradeDecision,
    AccountUpgradeRequestCreate,
    ChangePasswordRequest,
    InternalAuthzRequest,
    LoginRequest,
    ObjectGrantCreateRequest,
    ObjectPermissionsBatchRequest,
    PermissionIdsRequest,
    PermissionImportDecision,
    PermissionImportExemptionGrant,
    PermissionImportRequest,
    ProfileUpdateRequest,
    RoleCreateRequest,
    RoleDataScopesUpdateRequest,
    RoleInheritRequest,
    RoleIdsRequest,
    RoleUpdateRequest,
    SelectTenantRequest,
    SwitchTenantRequest,
    TenantCreateRequest,
    TenantMembersUpdateRequest,
    TenantUpdateRequest,
    OrgCreateRequest,
    OrgUpdateRequest,
    UserCreateRequest,
    UserDataScopesUpdateRequest,
    UserOrgAssignRequest,
    UserUpdateRequest,
)
from app.iam.service import (
    BASELINE_ROLE_CODES,
    IAMError,
    Principal,
    RequestMeta,
    baseline_role_code,
    clear_login_failures,
    get_membership,
    get_memberships,
    get_tenant_code,
    ensure_email_available,
    hash_password,
    login as iam_login,
    logout as iam_logout,
    refresh as iam_refresh,
    revoke_all_user_sessions,
    revoke_session,
    select_tenant as iam_select_tenant,
    switch_tenant as iam_switch_tenant,
    validate_new_password,
    validate_username,
    verify_password,
    write_audit,
)
from app.iam.settings import get_settings
from app.iam.security_center import (
    get_security_policy,
    password_expiration,
    validate_password_for_policy,
)
from app.iam.tenant_lifecycle import close_tenant
from app.iam.user_lifecycle import (
    purge_user_account,
    unbind_user_from_tenant,
)
from app.models.app import App
from app.services.notifications import (
    acknowledge_password_warning,
    create_onboarding_guide,
    now_ms,
    upsert_notification,
)
from app.services.access import client_ip_from_headers
from app.services.flow_service import (
    FlowServiceError,
    act_on_permission_import_task,
    pending_permission_import_tasks,
    select_permission_approver,
    submit_permission_import_approval,
)
from app.schemas.notification import (
    AnnouncementArchiveResponse,
    AnnouncementDraftItem,
    AnnouncementDraftListResponse,
    AnnouncementDraftRequest,
    AnnouncementSendResponse,
    AnnouncementSendRequest,
    AnnouncementSentListResponse,
)
from app.services.announcements import (
    archive_announcement,
    list_announcement_drafts,
    list_sent_announcements,
    save_announcement_draft,
    send_announcement,
)
from app.services.employee_refresh import refresh_employee_after_login
from app.models.role import Role
from app.models.app import App
from app.models.vm import VirtualMachine
from app.security import resolve_avatar_url

router = APIRouter(prefix="/api/v1/iam", tags=["IAM"])

REFRESH_COOKIE = "portal_refresh"
SESSION_COOKIE = "portal_session"


def _meta(request: Request) -> RequestMeta:
    return RequestMeta(
        ip=client_ip_from_headers(
            request.headers.get("x-forwarded-for"),
            request.headers.get("x-real-ip"),
            request.client.host if request.client else None,
        ),
        user_agent=request.headers.get("user-agent"),
        device_type=request.headers.get("x-device-type", "web")[:32],
        request_id=request.headers.get("x-request-id"),
        trace_id=request.headers.get("x-trace-id"),
    )


def _raise(exc: IAMError) -> None:
    headers: dict[str, str] = {}
    if exc.status_code == 401:
        headers["WWW-Authenticate"] = "Bearer"
    elif exc.status_code == 409:
        headers["Retry-After"] = "1"
    raise HTTPException(
        exc.status_code,
        exc.detail,
        headers=headers or None,
    )


def _utc(value: datetime | None, default: datetime | None = None) -> datetime | None:
    if value is None:
        return default
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _user_data_scope_view(row: IAMUserDataScope) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "resource_code": row.resource_code,
        "scope_type": row.scope_type,
        "org_ids": [int(value) for value in (row.org_ids or [])],
        "include_self": bool(row.include_self),
        "effect": row.effect,
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
        "field_mask": row.field_mask or {},
    }


def _object_grant_view(row: IAMObjectGrant) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "resource_code": row.resource_code,
        "object_id": row.object_id,
        "subject_type": row.subject_type,
        "subject_id": int(row.subject_id),
        "action_code": row.action_code,
        "effect": row.effect,
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
        "created_at": row.created_at,
    }


def _public_result(result: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in result.items() if key != "refresh_token"}


def _refresh_public_result(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "access_token": result["access_token"],
        "token_type": "bearer",
        "expires_in": int(result.get("expires_in") or 0),
    }


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"


def _user_view(user: IAMUser, roles: list[dict] | None = None) -> dict[str, Any]:
    return {
        "id": int(user.legacy_user_id or user.id),
        "uid": int(user.id),
        "legacy_user_id": int(user.legacy_user_id) if user.legacy_user_id else None,
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "avatar_url": resolve_avatar_url(user.avatar_url),
        "status": user.status,
        "user_type": user.user_type,
        "roles": roles or [],
        "must_change_password": bool(user.must_change_password),
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


def _role_view(role: IAMRole) -> dict[str, Any]:
    return {
        "id": int(role.id),
        "legacy_role_id": int(role.legacy_role_id) if role.legacy_role_id else None,
        "role_code": role.role_code,
        "name": role.role_name,
        "description": role.description,
        "role_type": role.role_type,
        "scope_level": role.scope_level,
        "is_system": bool(role.is_system),
        "is_assignable": bool(role.is_assignable),
        "status": role.status,
    }


async def _roles_for_user(db: AsyncSession, user_id: int, tenant_id: int) -> list[dict]:
    rows = (
        await db.execute(
            select(IAMRole)
            .join(IAMUserRole, IAMUserRole.role_id == IAMRole.id)
            .where(
                IAMUserRole.user_id == user_id,
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.deleted_at.is_(None),
            )
            .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).scalars().all()
    return [_role_view(role) for role in rows]


async def _user_record(
    db: AsyncSession, user_id: int
) -> tuple[IAMUser, IAMUserTenant] | None:
    row = (
        await db.execute(
            select(IAMUser, IAMUserTenant)
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .where(
                IAMUser.id == user_id,
                IAMUser.deleted_at.is_(None),
                IAMUserTenant.deleted_at.is_(None),
                IAMUserTenant.status == "active",
            )
            .order_by(IAMUserTenant.is_default.desc(), IAMUserTenant.id.asc())
            .limit(1)
        )
    ).first()
    return None if row is None else (row[0], row[1])


async def _role_ids_for_user(db: AsyncSession, user_id: int, tenant_id: int) -> list[int]:
    return list(
        (
            await db.execute(
                select(IAMUserRole.role_id).where(
                    IAMUserRole.user_id == user_id,
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )


@router.post("/auth/login")
async def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        result = await iam_login(db, req.username, req.password, _meta(request))
    except IAMError as exc:
        _raise(exc)
        raise AssertionError("unreachable")
    if result.get("refresh_token"):
        set_auth_cookies(response, str(result["refresh_token"]))
    if result.get("access_token") and result.get("tenant_id"):
        user_payload = result.get("user") or {}
        background_tasks.add_task(
            refresh_employee_after_login,
            tenant_id=int(result["tenant_id"]),
            legacy_user_id=int(
                user_payload.get("legacy_user_id")
                or user_payload.get("id")
                or 0
            ),
            access_token=str(result["access_token"]),
        )
    return _public_result(result)


@router.post("/auth/select-tenant")
async def select_tenant(
    req: SelectTenantRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        result = await iam_select_tenant(db, req.ticket, req.tenant_id, _meta(request))
    except IAMError as exc:
        _raise(exc)
        raise AssertionError("unreachable")
    if result.get("refresh_token"):
        set_auth_cookies(response, str(result["refresh_token"]))
    if result.get("access_token") and result.get("tenant_id"):
        user_payload = result.get("user") or {}
        background_tasks.add_task(
            refresh_employee_after_login,
            tenant_id=int(result["tenant_id"]),
            legacy_user_id=int(
                user_payload.get("legacy_user_id")
                or user_payload.get("id")
                or 0
            ),
            access_token=str(result["access_token"]),
        )
    return _public_result(result)


@router.post("/auth/switch-tenant")
async def switch_tenant(
    req: SwitchTenantRequest,
    request: Request,
    response: Response,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        result = await iam_switch_tenant(db, principal, req.tenant_id, _meta(request))
    except IAMError as exc:
        _raise(exc)
        raise AssertionError("unreachable")
    if result.get("refresh_token"):
        set_auth_cookies(response, str(result["refresh_token"]))
    return _public_result(result)


@router.post("/auth/refresh")
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _set_no_store(response)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        failure = JSONResponse(
            status_code=401,
            content={"detail": "刷新凭据不存在"},
        )
        clear_auth_cookies(failure)
        return failure
    try:
        result = await iam_refresh(db, token, _meta(request))
    except IAMError as exc:
        if exc.status_code == 401:
            failure = JSONResponse(
                status_code=401,
                content={"detail": exc.detail},
                headers={"WWW-Authenticate": "Bearer"},
            )
            clear_auth_cookies(failure)
            return failure
        _raise(exc)
        raise AssertionError("unreachable")
    if result.get("refresh_token"):
        set_auth_cookies(response, str(result["refresh_token"]))
    return _refresh_public_result(result)


@router.post("/auth/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    try:
        await iam_logout(db, request.cookies.get(REFRESH_COOKIE))
    finally:
        clear_auth_cookies(response)
    return {"ok": True}


@router.post("/auth/logout-all")
async def logout_all(
    response: Response,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    await revoke_all_user_sessions(db, principal.user_id, "logout_all")
    await db.commit()
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/auth/me")
async def me(
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(IAMUser, principal.user_id)
    if user is None:
        raise HTTPException(401, "账号不存在")
    return {
        **_user_view(user, await _roles_for_user(db, principal.user_id, principal.tenant_id)),
        "permissions": sorted(principal.permissions),
        "tenant_id": principal.tenant_id,
        "tenant_code": principal.tenant_code,
        "membership_type": principal.membership_type,
        "must_change_password": principal.must_change_password,
    }


@router.patch("/auth/me")
async def update_me(
    req: ProfileUpdateRequest,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(IAMUser, principal.user_id)
    if user is None:
        raise HTTPException(404, "账号不存在")
    if req.email is not None:
        email = str(req.email).strip()
        if email:
            duplicate = (
                await db.execute(
                    select(IAMUser.id).where(
                        func.lower(IAMUser.email) == email.lower(),
                        IAMUser.id != user.id,
                        IAMUser.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if duplicate:
                raise HTTPException(409, "邮箱已被其他账号使用")
        user.email = email or None
    if req.display_name is not None:
        user.display_name = req.display_name.strip() or None
    if req.avatar_url is not None:
        user.avatar_url = req.avatar_url.strip()[:1000] or None
    user.updated_at = datetime.now(timezone.utc)
    await sync_user_and_roles(db, user)
    await db.commit()
    return await me(principal, db)


@router.get("/auth/me/tenants")
async def my_tenants(
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    memberships = await get_memberships(db, principal.user_id)
    items = []
    for membership in memberships:
        from app.iam.models import IAMTenant

        tenant = await db.get(IAMTenant, membership.tenant_id)
        items.append(
            {
                "tenant_id": int(membership.tenant_id),
                "tenant_code": await get_tenant_code(db, membership.tenant_id),
                "tenant_name": tenant.name if tenant else "",
                "membership_type": membership.membership_type,
                "is_default": bool(membership.is_default),
                "status": membership.status,
                "is_current": int(membership.tenant_id) == principal.tenant_id,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/auth/me/permissions")
async def my_permissions(principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return {
        "items": sorted(principal.permissions),
        "denied": sorted(principal.denied_permissions),
        "is_platform_admin": principal.is_platform_admin,
    }


async def _tenant_view(
    db: AsyncSession, tenant: IAMTenant
) -> dict[str, Any]:
    user_count = (
        await db.execute(
            select(func.count(IAMUserTenant.id)).where(
                IAMUserTenant.tenant_id == tenant.id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    role_count = (
        await db.execute(
            select(func.count(IAMRole.id)).where(
                IAMRole.tenant_id == tenant.id,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    parent = (
        await db.get(IAMTenant, tenant.parent_tenant_id)
        if tenant.parent_tenant_id
        else None
    )
    return {
        "id": int(tenant.id),
        "code": tenant.code,
        "name": tenant.name,
        "short_name": tenant.short_name,
        "tenant_type": tenant.tenant_type,
        "parent_tenant_id": int(tenant.parent_tenant_id) if tenant.parent_tenant_id else None,
        "parent_name": parent.name if parent else None,
        "domain": tenant.domain,
        "logo_url": tenant.logo_url,
        "locale": tenant.locale,
        "time_zone": tenant.time_zone,
        "max_user_count": tenant.max_user_count,
        "expire_at": tenant.expire_at,
        "status": tenant.status,
        "remark": tenant.remark,
        "user_count": int(user_count or 0),
        "role_count": int(role_count or 0),
        "created_at": tenant.created_at,
    }


async def _ensure_tenant_code_available(
    db: AsyncSession, code: str, exclude_id: int | None = None
) -> None:
    query = select(IAMTenant.id).where(
        func.lower(IAMTenant.code) == code.lower(),
        IAMTenant.deleted_at.is_(None),
    )
    if exclude_id is not None:
        query = query.where(IAMTenant.id != exclude_id)
    if (await db.execute(query)).scalar_one_or_none() is not None:
        raise HTTPException(409, f"租户编码 '{code}' 已存在")


async def _ensure_tenant_domain_available(
    db: AsyncSession, domain: str | None, exclude_id: int | None = None
) -> None:
    if not domain:
        return
    query = select(IAMTenant.id).where(
        func.lower(IAMTenant.domain) == domain.lower(),
        IAMTenant.deleted_at.is_(None),
    )
    if exclude_id is not None:
        query = query.where(IAMTenant.id != exclude_id)
    if (await db.execute(query)).scalar_one_or_none() is not None:
        raise HTTPException(409, f"租户域名 '{domain}' 已被使用")


async def _clone_tenant_roles(
    db: AsyncSession,
    source_tenant_id: int,
    target_tenant_id: int,
    created_by: int,
) -> dict[str, IAMRole]:
    source_roles = list(
        (
            await db.execute(
                select(IAMRole)
                .where(
                    IAMRole.tenant_id == source_tenant_id,
                    IAMRole.deleted_at.is_(None),
                )
                .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
            )
        ).scalars().all()
    )
    if not source_roles:
        raise HTTPException(500, "源租户没有可复制的角色")
    source_ids = [int(role.id) for role in source_roles]
    cloned: dict[str, IAMRole] = {}
    role_map: dict[int, int] = {}
    for source in source_roles:
        role = IAMRole(
            tenant_id=target_tenant_id,
            role_code=source.role_code,
            role_name=source.role_name,
            legacy_role_id=None,
            role_type=source.role_type,
            scope_level=source.scope_level,
            is_system=bool(source.is_system),
            is_assignable=bool(source.is_assignable),
            sort_order=int(source.sort_order or 0),
            status=source.status,
            description=source.description,
            remark=source.remark,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(role)
        await db.flush()
        cloned[str(role.role_code)] = role
        role_map[int(source.id)] = int(role.id)
    source_permissions = (
        await db.execute(
            select(IAMRolePermission).where(
                IAMRolePermission.tenant_id == source_tenant_id,
                IAMRolePermission.role_id.in_(source_ids),
                IAMRolePermission.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    for source in source_permissions:
        db.add(
            IAMRolePermission(
                tenant_id=target_tenant_id,
                role_id=role_map[int(source.role_id)],
                permission_id=int(source.permission_id),
                effect=source.effect,
                granted_by=created_by,
                granted_at=source.granted_at,
                remark=source.remark,
            )
        )
    source_inherits = (
        await db.execute(
            select(IAMRoleInherit).where(
                IAMRoleInherit.tenant_id == source_tenant_id,
                IAMRoleInherit.role_id.in_(source_ids),
                IAMRoleInherit.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    for source in source_inherits:
        if int(source.role_id) not in role_map or int(source.inherits_role_id) not in role_map:
            continue
        db.add(
            IAMRoleInherit(
                tenant_id=target_tenant_id,
                role_id=role_map[int(source.role_id)],
                inherits_role_id=role_map[int(source.inherits_role_id)],
                include_permissions=bool(source.include_permissions),
                include_resources=bool(source.include_resources),
                created_by=created_by,
            )
        )
    await db.flush()
    return cloned


@router.get("/tenants")
async def list_tenants(
    principal: Principal = Depends(require_permission("iam:tenant:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        (
            await db.execute(
                select(IAMTenant)
                .where(IAMTenant.deleted_at.is_(None))
                .order_by(IAMTenant.id.asc())
            )
        ).scalars().all()
    )
    return {"items": [await _tenant_view(db, row) for row in rows], "total": len(rows)}


@router.get("/group-profile")
async def group_profile(
    principal: Principal = Depends(
        require_permission("portal:group-profile:read")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tenant = await db.get(IAMTenant, principal.tenant_id)
    if tenant is None or tenant.deleted_at is not None:
        raise HTTPException(404, "集团信息不存在")
    details_visible = principal.has_permission(
        "portal:group-profile:details"
    )
    output: dict[str, Any] = {
        "id": int(tenant.id),
        "code": tenant.code,
        "name": tenant.name,
        "short_name": tenant.short_name,
        "tenant_type": tenant.tenant_type,
        "logo_url": tenant.logo_url,
        "status": tenant.status,
        "remark": tenant.remark,
        "details_visible": details_visible,
    }
    if details_visible:
        user_count = (
            await db.execute(
                select(func.count(IAMUserTenant.id)).where(
                    IAMUserTenant.tenant_id == tenant.id,
                    IAMUserTenant.status == "active",
                    IAMUserTenant.deleted_at.is_(None),
                )
            )
        ).scalar_one()
        role_count = (
            await db.execute(
                select(func.count(IAMRole.id)).where(
                    IAMRole.tenant_id == tenant.id,
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalar_one()
        output.update(
            {
                "user_count": int(user_count or 0),
                "role_count": int(role_count or 0),
                "domain": tenant.domain,
                "time_zone": tenant.time_zone,
                "created_at": tenant.created_at,
            }
        )
    return output


@router.post("/tenants", status_code=201)
async def create_tenant(
    req: TenantCreateRequest,
    principal: Principal = Depends(require_permission("iam:tenant:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _ensure_tenant_code_available(db, req.code)
    await _ensure_tenant_domain_available(db, req.domain)
    if req.parent_tenant_id is not None:
        parent = await db.get(IAMTenant, req.parent_tenant_id)
        if parent is None or parent.deleted_at is not None:
            raise HTTPException(400, "上级租户不存在")
    tenant = IAMTenant(
        tenant_id=0,
        code=req.code,
        name=req.name,
        short_name=req.short_name,
        tenant_type=req.tenant_type,
        parent_tenant_id=req.parent_tenant_id,
        domain=req.domain,
        logo_url=req.logo_url,
        locale=req.locale,
        time_zone=req.time_zone,
        max_user_count=req.max_user_count,
        expire_at=req.expire_at,
        status=req.status,
        remark=req.remark,
        created_by=principal.user_id,
        updated_by=principal.user_id,
    )
    db.add(tenant)
    await db.flush()
    tenant.tenant_id = tenant.id
    roles = await _clone_tenant_roles(db, 1, int(tenant.id), principal.user_id)
    admin_role = roles.get("admin")
    if admin_role is None:
        raise HTTPException(500, "模板租户缺少 admin 角色")
    db.add(
        IAMUserTenant(
            tenant_id=tenant.id,
            user_id=principal.user_id,
            membership_type="employee",
            is_default=False,
            perm_version=1,
            status="active",
            source="manual",
            created_by=principal.user_id,
            updated_by=principal.user_id,
        )
    )
    await db.flush()
    db.add(
        IAMUserRole(
            tenant_id=tenant.id,
            user_id=principal.user_id,
            role_id=admin_role.id,
            grant_source="manual",
            status="active",
            granted_by=principal.user_id,
        )
    )
    await write_audit(
        db,
        principal,
        "iam",
        "tenant_create",
        "iam_tenant",
        str(tenant.id),
        after={"code": tenant.code, "name": tenant.name},
    )
    await db.commit()
    return await _tenant_view(db, tenant)


@router.patch("/tenants/{tenant_id}")
async def update_tenant(
    tenant_id: int,
    req: TenantUpdateRequest,
    principal: Principal = Depends(require_permission("iam:tenant:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tenant = await db.get(IAMTenant, tenant_id)
    if tenant is None or tenant.deleted_at is not None:
        raise HTTPException(404, "租户不存在")
    data = req.model_dump(exclude_unset=True)
    if "domain" in data:
        await _ensure_tenant_domain_available(db, data["domain"], tenant_id)
    if "parent_tenant_id" in data and data["parent_tenant_id"]:
        if int(data["parent_tenant_id"]) == tenant_id:
            raise HTTPException(400, "租户不能将自己设为上级")
        parent = await db.get(IAMTenant, data["parent_tenant_id"])
        if parent is None or parent.deleted_at is not None:
            raise HTTPException(400, "上级租户不存在")
    for key, value in data.items():
        setattr(tenant, key, value)
    tenant.updated_by = principal.user_id
    await write_audit(
        db, principal, "iam", "tenant_update", "iam_tenant", str(tenant.id), after=data
    )
    await db.commit()
    return await _tenant_view(db, tenant)


@router.delete("/tenants/{tenant_id}")
async def delete_tenant(
    tenant_id: int,
    principal: Principal = Depends(
        require_permission("iam:tenant:delete")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """Close a tenant permanently. This operation is restricted to admin."""
    if "admin" not in principal.role_codes:
        raise HTTPException(403, "仅 admin 角色可以删除租户")
    tenant = await db.get(IAMTenant, tenant_id)
    if tenant is None or tenant.deleted_at is not None:
        raise HTTPException(404, "租户不存在")
    if tenant.id == principal.tenant_id:
        raise HTTPException(400, "不能删除当前正在使用的租户")
    child_count = (
        await db.execute(
            select(func.count(IAMTenant.id)).where(
                IAMTenant.parent_tenant_id == tenant.id,
                IAMTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    if int(child_count or 0) > 0:
        raise HTTPException(400, "请先删除或迁移下级租户")
    before = {
        "code": tenant.code,
        "name": tenant.name,
        "status": tenant.status,
    }
    await close_tenant(db, tenant)
    tenant.updated_by = principal.user_id
    await write_audit(
        db,
        principal,
        "iam",
        "tenant_delete",
        "iam_tenant",
        str(tenant.id),
        before=before,
        after={"status": "closed", "deleted": True},
    )
    await db.commit()
    return {"ok": True}


@router.get("/tenants/{tenant_id}/members")
async def tenant_members(
    tenant_id: int,
    principal: Principal = Depends(require_permission("iam:tenant:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tenant = await db.get(IAMTenant, tenant_id)
    if tenant is None or tenant.deleted_at is not None:
        raise HTTPException(404, "租户不存在")
    rows = (
        await db.execute(
            select(IAMUserTenant, IAMUser)
            .join(IAMUser, IAMUser.id == IAMUserTenant.user_id)
            .where(
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.deleted_at.is_(None),
            )
            .order_by(IAMUser.id.asc())
        )
    ).all()
    return {
        "items": [
            {
                "user_id": int(user.id),
                "username": user.username,
                "display_name": user.display_name,
                "status": user.status,
                "user_type": user.user_type,
                "membership_type": membership.membership_type,
                "is_default": bool(membership.is_default),
                "joined_at": membership.joined_at,
                "roles": await _roles_for_user(db, int(user.id), tenant_id),
            }
            for membership, user in rows
        ],
        "total": len(rows),
    }


@router.get("/tenants/user-options")
async def tenant_user_options(
    principal: Principal = Depends(
        require_permission("iam:tenant:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(IAMUser)
            .where(
                IAMUser.deleted_at.is_(None),
                IAMUser.status == "active",
            )
            .order_by(IAMUser.username.asc())
            .limit(2000)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": int(user.id),
                "username": user.username,
                "display_name": user.display_name,
                "email": user.email,
                "status": user.status,
                "user_type": user.user_type,
            }
            for user in rows
        ],
        "total": len(rows),
    }


@router.put("/tenants/{tenant_id}/members")
async def set_tenant_members(
    tenant_id: int,
    req: TenantMembersUpdateRequest,
    principal: Principal = Depends(require_permission("iam:tenant:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tenant = await db.get(IAMTenant, tenant_id)
    if tenant is None or tenant.deleted_at is not None:
        raise HTTPException(404, "租户不存在")
    items = {item.user_id: item for item in req.members}
    if len(items) != len(req.members):
        raise HTTPException(400, "成员列表不能重复")
    if tenant.id == principal.tenant_id and principal.user_id not in items:
        raise HTTPException(400, "不能把当前账号移出当前租户")
    if tenant.max_user_count and len(items) > tenant.max_user_count:
        raise HTTPException(400, "成员数量超过租户上限")
    existing_rows = (
        await db.execute(
            select(IAMUserTenant).where(
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    existing = {int(row.user_id): row for row in existing_rows}
    users = (
        await db.execute(
            select(IAMUser).where(
                IAMUser.id.in_(items.keys()),
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalars().all() if items else []
    users_by_id = {int(user.id): user for user in users}
    missing_user_ids = sorted(set(items) - set(users_by_id))
    if missing_user_ids:
        raise HTTPException(400, "成员中包含不存在或已删除的账号，请刷新后重试")
    inactive_new_users = [
        user
        for user in users
        if user.status != "active" and int(user.id) not in existing
    ]
    if inactive_new_users:
        names = "、".join(
            user.display_name or user.username
            for user in inactive_new_users[:5]
        )
        raise HTTPException(400, f"停用账号不能新增为成员：{names}")
    now = datetime.now(timezone.utc)
    removed: list[int] = []
    for user_id, row in existing.items():
        if user_id not in items and row.status == "active":
            row.status = "left"
            row.left_at = now
            row.deleted_at = now
            row.is_default = False
            row.updated_by = principal.user_id
            removed.append(user_id)
    for user_id, item in items.items():
        row = existing.get(user_id)
        # Disabled accounts may keep an existing membership, but cannot be
        # newly assigned or silently re-enabled by a tenant-member update.
        if users_by_id[user_id].status != "active":
            continue
        if row is None:
            row = IAMUserTenant(
                tenant_id=tenant_id,
                user_id=user_id,
                membership_type=item.membership_type,
                is_default=item.is_default,
                perm_version=1,
                status="active",
                source="manual",
                joined_at=now,
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            db.add(row)
        else:
            row.status = "active"
            row.left_at = None
            row.deleted_at = None
            row.membership_type = item.membership_type
            row.is_default = item.is_default
            row.updated_by = principal.user_id
        if item.is_default:
            await db.execute(
                update(IAMUserTenant)
                .where(
                    IAMUserTenant.user_id == user_id,
                    IAMUserTenant.tenant_id != tenant_id,
                    IAMUserTenant.deleted_at.is_(None),
                )
                .values(is_default=False)
            )
    await db.flush()
    baseline_role_codes = {
        "employee": "employee",
        "guest": "guest",
        "supplier": "supplier",
    }
    for user_id, item in items.items():
        if users_by_id[user_id].status != "active":
            continue
        desired_code = baseline_role_codes.get(item.membership_type)
        baseline_roles = (
            await db.execute(
                select(IAMRole)
                .join(IAMUserRole, IAMUserRole.role_id == IAMRole.id)
                .where(
                    IAMRole.tenant_id == tenant_id,
                    IAMRole.role_code.in_(
                        ("employee", "guest", "supplier")
                    ),
                    IAMRole.deleted_at.is_(None),
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.user_id == user_id,
                    IAMUserRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        for role in baseline_roles:
            if desired_code and role.role_code == desired_code:
                continue
            await db.execute(
                update(IAMUserRole)
                .where(
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.user_id == user_id,
                    IAMUserRole.role_id == role.id,
                    IAMUserRole.deleted_at.is_(None),
                )
                .values(
                    status="revoked",
                    deleted_at=now,
                    updated_at=now,
                )
            )
        if desired_code:
            role = (
                await db.execute(
                    select(IAMRole).where(
                        IAMRole.tenant_id == tenant_id,
                        IAMRole.role_code == desired_code,
                        IAMRole.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if role is None:
                raise HTTPException(
                    500,
                    f"租户缺少基础角色 {desired_code}",
                )
            existing_assignment = (
                await db.execute(
                    select(IAMUserRole).where(
                        IAMUserRole.tenant_id == tenant_id,
                        IAMUserRole.user_id == user_id,
                        IAMUserRole.role_id == role.id,
                        IAMUserRole.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if existing_assignment is None:
                db.add(
                    IAMUserRole(
                        tenant_id=tenant_id,
                        user_id=user_id,
                        role_id=role.id,
                        grant_source="sync",
                        status="active",
                        granted_by=principal.user_id,
                    )
                )
            else:
                existing_assignment.status = "active"
                existing_assignment.deleted_at = None
                existing_assignment.updated_by = principal.user_id
    if removed:
        await db.execute(
            update(IAMUserRole)
            .where(
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.user_id.in_(removed),
                IAMUserRole.deleted_at.is_(None),
            )
            .values(status="revoked", deleted_at=now, updated_at=now)
        )
        for user_id in removed:
            await revoke_all_user_sessions(db, user_id, "tenant_membership_removed")
    await write_audit(
        db,
        principal,
        "iam",
        "tenant_members_update",
        "iam_tenant",
        str(tenant.id),
        after={"user_ids": sorted(items.keys()), "removed": removed},
    )
    await db.commit()
    return await tenant_members(tenant_id, principal, db)


@router.post("/auth/change-password")
async def change_password(
    req: ChangePasswordRequest,
    response: Response,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    user = await db.get(IAMUser, principal.user_id)
    if user is None or not verify_password(req.old_password, user.password_hash):
        raise HTTPException(400, "原密码错误")
    if req.old_password == req.new_password:
        raise HTTPException(400, "新密码不能与原密码相同")
    policy = await get_security_policy(db, principal.tenant_id)
    try:
        validate_password_for_policy(req.new_password, policy)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    user.password_hash = hash_password(req.new_password)
    user.password_changed_at = datetime.now(timezone.utc)
    user.password_expires_at = password_expiration(policy)
    user.must_change_password = False
    await acknowledge_password_warning(
        db, user.username, principal.tenant_id
    )
    await revoke_all_user_sessions(db, principal.user_id, "password_changed")
    await sync_user_and_roles(db, user)
    await write_audit(db, principal, "iam", "password_change", "iam_user", str(user.id))
    await db.commit()
    clear_auth_cookies(response)
    return {"ok": True, "re_login_required": True}


@router.get("/.well-known/jwks.json")
async def jwks_endpoint() -> dict[str, Any]:
    return jwks()


async def _org_member_counts(
    db: AsyncSession, orgs: list[IAMOrg]
) -> tuple[dict[int, int], dict[int, int]]:
    if not orgs:
        return {}, {}

    tenant_id = int(orgs[0].tenant_id)
    org_ids = [int(org.id) for org in orgs]
    direct_rows = (
        await db.execute(
            select(
                IAMUserOrg.org_id,
                func.count(func.distinct(IAMUserOrg.user_id)),
            )
            .where(
                IAMUserOrg.tenant_id == tenant_id,
                IAMUserOrg.org_id.in_(org_ids),
                IAMUserOrg.deleted_at.is_(None),
            )
            .group_by(IAMUserOrg.org_id)
        )
    ).all()
    direct_counts = {
        int(org_id): int(count or 0) for org_id, count in direct_rows
    }

    parent_org = aliased(IAMOrg)
    child_org = aliased(IAMOrg)
    subtree_rows = (
        await db.execute(
            select(
                parent_org.id,
                func.count(func.distinct(IAMUserOrg.user_id)),
            )
            .join(
                child_org,
                child_org.path.like(
                    func.concat(parent_org.path, "%")
                ),
            )
            .join(IAMUserOrg, IAMUserOrg.org_id == child_org.id)
            .where(
                parent_org.tenant_id == tenant_id,
                parent_org.id.in_(org_ids),
                parent_org.deleted_at.is_(None),
                child_org.tenant_id == tenant_id,
                child_org.deleted_at.is_(None),
                IAMUserOrg.tenant_id == tenant_id,
                IAMUserOrg.deleted_at.is_(None),
            )
            .group_by(parent_org.id)
        )
    ).all()
    subtree_counts = {
        int(org_id): int(count or 0) for org_id, count in subtree_rows
    }
    return direct_counts, subtree_counts


async def _org_view(
    db: AsyncSession,
    org: IAMOrg,
    direct_count: int | None = None,
    subtree_count: int | None = None,
) -> dict[str, Any]:
    if direct_count is None or subtree_count is None:
        direct_counts, subtree_counts = await _org_member_counts(db, [org])
        direct_count = direct_counts.get(int(org.id), 0)
        subtree_count = subtree_counts.get(int(org.id), 0)
    return {
        "id": int(org.id),
        "tenant_id": int(org.tenant_id),
        "parent_id": int(org.parent_id) if org.parent_id else None,
        "code": org.code,
        "name": org.name,
        "org_type": org.org_type,
        "path": org.path,
        "depth": int(org.depth),
        "sort_order": int(org.sort_order or 0),
        "status": org.status,
        "user_count": int(direct_count),
        "subtree_user_count": int(subtree_count),
        "created_at": org.created_at,
    }


@router.get("/orgs")
async def list_orgs(
    principal: Principal = Depends(require_permission("iam:org:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(IAMOrg)
            .where(
                IAMOrg.tenant_id == principal.tenant_id,
                IAMOrg.deleted_at.is_(None),
            )
            .order_by(IAMOrg.sort_order.asc(), IAMOrg.id.asc())
        )
    ).scalars().all()
    direct_counts, subtree_counts = await _org_member_counts(db, list(rows))
    views = [
        await _org_view(
            db,
            row,
            direct_counts.get(int(row.id), 0),
            subtree_counts.get(int(row.id), 0),
        )
        for row in rows
    ]
    children: dict[int | None, list[dict[str, Any]]] = {}
    for item in views:
        children.setdefault(item["parent_id"], []).append(item)
    for items in children.values():
        items.sort(
            key=lambda item: (
                int(item.get("sort_order") or 0),
                int(item["id"]),
            )
        )
    ordered: list[dict[str, Any]] = []

    def append_branch(parent_id: int | None) -> None:
        for child in children.get(parent_id, []):
            ordered.append(child)
            append_branch(int(child["id"]))

    append_branch(None)
    if len(ordered) != len(views):
        ordered_ids = {int(item["id"]) for item in ordered}
        ordered.extend(
            item for item in views if int(item["id"]) not in ordered_ids
        )
    return {
        "items": ordered,
        "total": len(rows),
    }


@router.post("/orgs", status_code=201)
async def create_org(
    req: OrgCreateRequest,
    principal: Principal = Depends(require_permission("iam:org:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    duplicate = (
        await db.execute(
            select(IAMOrg.id).where(
                IAMOrg.tenant_id == principal.tenant_id,
                func.lower(IAMOrg.code) == req.code.lower(),
                IAMOrg.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if duplicate:
        raise HTTPException(409, "组织编码已存在")
    parent = None
    if req.parent_id is not None:
        parent = await db.get(IAMOrg, req.parent_id)
        if (
            parent is None
            or parent.tenant_id != principal.tenant_id
            or parent.deleted_at is not None
        ):
            raise HTTPException(400, "上级组织不存在")
    org = IAMOrg(
        tenant_id=principal.tenant_id,
        parent_id=req.parent_id,
        code=req.code,
        name=req.name,
        org_type=req.org_type,
        depth=(int(parent.depth) + 1) if parent else 1,
        sort_order=req.sort_order,
        status=req.status,
        created_by=principal.user_id,
        updated_by=principal.user_id,
    )
    db.add(org)
    await db.flush()
    org.path = f"{parent.path}{org.id}/" if parent else f"/{org.id}/"
    await write_audit(
        db, principal, "iam", "org_create", "iam_org", str(org.id),
        after={"code": org.code, "name": org.name, "path": org.path},
    )
    await db.commit()
    return await _org_view(db, org)


@router.get("/orgs/user-assignments")
async def org_user_assignments(
    principal: Principal = Depends(require_permission("iam:org:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return current-tenant members together with their org assignments.

    The user-management response exposes both legacy ``id`` and IAM ``uid``.
    Organization endpoints require the IAM ID, so loading assignments in one
    tenant-scoped response avoids ambiguous IDs and N+1 requests.
    """
    rows = (
        await db.execute(
            select(IAMUserTenant, IAMUser)
            .join(IAMUser, IAMUser.id == IAMUserTenant.user_id)
            .where(
                IAMUserTenant.tenant_id == principal.tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.deleted_at.is_(None),
            )
            .order_by(IAMUser.username.asc(), IAMUser.id.asc())
        )
    ).all()
    links = (
        await db.execute(
            select(IAMUserOrg).where(
                IAMUserOrg.tenant_id == principal.tenant_id,
                IAMUserOrg.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    assignments: dict[int, list[IAMUserOrg]] = {}
    for link in links:
        assignments.setdefault(int(link.user_id), []).append(link)
    role_rows = (
        await db.execute(
            select(
                IAMUserRole.user_id,
                IAMRole.id,
                IAMRole.role_code,
                IAMRole.role_name,
            )
            .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
            .where(
                IAMUserRole.tenant_id == principal.tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.tenant_id == principal.tenant_id,
                IAMRole.deleted_at.is_(None),
            )
            .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).all()
    roles_by_user: dict[int, list[dict[str, Any]]] = {}
    for row in role_rows:
        roles_by_user.setdefault(int(row.user_id), []).append(
            {
                "id": int(row.id),
                "role_code": row.role_code,
                "name": row.role_name,
            }
        )

    items = []
    for membership, user in rows:
        user_links = assignments.get(int(user.id), [])
        primary_org_id = (
            int(membership.primary_org_id)
            if membership.primary_org_id
            else next(
                (
                    int(link.org_id)
                    for link in user_links
                    if link.is_primary
                ),
                None,
            )
        )
        items.append(
            {
                "user_id": int(user.id),
                "username": user.username,
                "display_name": user.display_name,
                "email": user.email,
                "status": user.status,
                "org_ids": sorted(int(link.org_id) for link in user_links),
                "primary_org_id": primary_org_id,
                "roles": roles_by_user.get(int(user.id), []),
            }
        )
    return {"items": items, "total": len(items)}


@router.patch("/orgs/{org_id}")
async def update_org(
    org_id: int,
    req: OrgUpdateRequest,
    principal: Principal = Depends(require_permission("iam:org:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    org = await db.get(IAMOrg, org_id)
    if (
        org is None
        or org.tenant_id != principal.tenant_id
        or org.deleted_at is not None
    ):
        raise HTTPException(404, "组织不存在")
    data = req.model_dump(exclude_unset=True)
    if "parent_id" in data:
        new_parent_id = data["parent_id"]
        if new_parent_id == org.id:
            raise HTTPException(400, "组织不能以自己为上级")
        parent = await db.get(IAMOrg, new_parent_id) if new_parent_id else None
        if new_parent_id and (
            parent is None
            or parent.tenant_id != principal.tenant_id
            or parent.deleted_at is not None
        ):
            raise HTTPException(400, "上级组织不存在")
        if parent and str(parent.path).startswith(str(org.path)):
            raise HTTPException(400, "不能移动到自己的下级组织")
        old_path = str(org.path)
        org.parent_id = new_parent_id
        org.depth = int(parent.depth) + 1 if parent else 1
        org.path = f"{parent.path}{org.id}/" if parent else f"/{org.id}/"
        descendants = (
            await db.execute(
                select(IAMOrg).where(
                    IAMOrg.tenant_id == principal.tenant_id,
                    IAMOrg.path.like(f"{old_path}%"),
                    IAMOrg.id != org.id,
                    IAMOrg.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        delta = org.depth - (
            old_path.count("/") - 1
        )
        for child in descendants:
            child.path = str(org.path) + str(child.path)[len(old_path):]
            child.depth = max(1, int(child.depth) + delta)
    for field in ("name", "org_type", "sort_order", "status"):
        if field in data:
            setattr(org, field, data[field])
    org.updated_by = principal.user_id
    org.updated_at = datetime.now(timezone.utc)
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.tenant_id == principal.tenant_id,
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(
            perm_version=IAMUserTenant.perm_version + 1,
            updated_at=org.updated_at,
        )
    )
    await write_audit(
        db, principal, "iam", "org_update", "iam_org", str(org.id), after=data
    )
    await db.commit()
    return await _org_view(db, org)


@router.delete("/orgs/{org_id}")
async def delete_org(
    org_id: int,
    principal: Principal = Depends(require_permission("iam:org:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    org = await db.get(IAMOrg, org_id)
    if (
        org is None
        or org.tenant_id != principal.tenant_id
        or org.deleted_at is not None
    ):
        raise HTTPException(404, "组织不存在")
    child = (
        await db.execute(
            select(IAMOrg.id).where(
                IAMOrg.parent_id == org.id,
                IAMOrg.deleted_at.is_(None),
            ).limit(1)
        )
    ).scalar_one_or_none()
    assigned = (
        await db.execute(
            select(IAMUserOrg.id).where(
                IAMUserOrg.org_id == org.id,
                IAMUserOrg.deleted_at.is_(None),
            ).limit(1)
        )
    ).scalar_one_or_none()
    if child or assigned:
        raise HTTPException(409, "组织存在下级或成员，不能删除")
    org.deleted_at = datetime.now(timezone.utc)
    org.status = "disabled"
    await write_audit(
        db, principal, "iam", "org_delete", "iam_org", str(org.id)
    )
    await db.commit()
    return {"ok": True}


@router.get("/users/{user_id}/orgs")
async def user_orgs(
    user_id: int,
    principal: Principal = Depends(require_permission("iam:org:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if await get_membership(db, user_id, principal.tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")
    rows = (
        await db.execute(
            select(IAMUserOrg, IAMOrg)
            .join(IAMOrg, IAMOrg.id == IAMUserOrg.org_id)
            .where(
                IAMUserOrg.tenant_id == principal.tenant_id,
                IAMUserOrg.user_id == user_id,
                IAMUserOrg.deleted_at.is_(None),
                IAMOrg.deleted_at.is_(None),
            )
            .order_by(IAMUserOrg.is_primary.desc(), IAMOrg.path.asc())
        )
    ).all()
    return {
        "items": [
            {
                "org_id": int(org.id),
                "code": org.code,
                "name": org.name,
                "path": org.path,
                "is_primary": bool(link.is_primary),
            }
            for link, org in rows
        ]
    }


@router.put("/users/{user_id}/orgs")
async def set_user_orgs(
    user_id: int,
    req: UserOrgAssignRequest,
    principal: Principal = Depends(require_permission("iam:org:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    membership = await get_membership(db, user_id, principal.tenant_id)
    if membership is None:
        raise HTTPException(404, "用户不属于当前租户")
    org_ids = sorted(set(req.org_ids))
    if req.primary_org_id is not None and req.primary_org_id not in org_ids:
        raise HTTPException(400, "主组织必须在用户组织列表中")
    orgs = (
        await db.execute(
            select(IAMOrg).where(
                IAMOrg.id.in_(org_ids),
                IAMOrg.tenant_id == principal.tenant_id,
                IAMOrg.deleted_at.is_(None),
                IAMOrg.status == "enabled",
            )
        )
    ).scalars().all() if org_ids else []
    if len(orgs) != len(org_ids):
        raise HTTPException(400, "部分组织不存在或已停用")
    primary_id = req.primary_org_id or (org_ids[0] if org_ids else None)
    current_links = (
        await db.execute(
            select(IAMUserOrg).where(
                IAMUserOrg.tenant_id == principal.tenant_id,
                IAMUserOrg.user_id == user_id,
                IAMUserOrg.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    current_org_ids = {int(link.org_id) for link in current_links}
    current_primary_id = (
        int(membership.primary_org_id)
        if membership.primary_org_id
        else next(
            (
                int(link.org_id)
                for link in current_links
                if link.is_primary
            ),
            None,
        )
    )
    if current_org_ids == set(org_ids) and current_primary_id == primary_id:
        return await user_orgs(user_id, principal, db)
    now = datetime.now(timezone.utc)
    await db.execute(
        update(IAMUserOrg)
        .where(
            IAMUserOrg.tenant_id == principal.tenant_id,
            IAMUserOrg.user_id == user_id,
            IAMUserOrg.deleted_at.is_(None),
        )
        .values(deleted_at=now)
    )
    for org_id in org_ids:
        db.add(
            IAMUserOrg(
                tenant_id=principal.tenant_id,
                user_id=user_id,
                org_id=org_id,
                is_primary=org_id == primary_id,
                created_by=principal.user_id,
            )
        )
    membership.primary_org_id = primary_id
    membership.perm_version = int(membership.perm_version) + 1
    membership.updated_at = now
    await write_audit(
        db,
        principal,
        "iam",
        "user_org_update",
        "iam_user",
        str(user_id),
        after={"org_ids": org_ids, "primary_org_id": primary_id},
    )
    await db.commit()
    return await user_orgs(user_id, principal, db)


@router.get("/roles/{role_id}/data-scopes")
async def role_data_scopes(
    role_id: int,
    principal: Principal = Depends(require_permission("iam:data-scope:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await _find_role_for_tenant(db, role_id, principal.tenant_id)
    rows = (
        await db.execute(
            select(IAMRoleDataScope).where(
                IAMRoleDataScope.tenant_id == principal.tenant_id,
                IAMRoleDataScope.role_id == role_id,
                IAMRoleDataScope.deleted_at.is_(None),
            ).order_by(IAMRoleDataScope.resource_code.asc())
        )
    ).scalars().all()
    return [
        {
            "id": int(row.id),
            "resource_code": row.resource_code,
            "scope_type": row.scope_type,
            "field_mask": row.field_mask or {},
        }
        for row in rows
    ]


@router.put("/roles/{role_id}/data-scopes")
async def set_role_data_scopes(
    role_id: int,
    req: RoleDataScopesUpdateRequest,
    principal: Principal = Depends(require_permission("iam:data-scope:assign")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    await _find_role_for_tenant(db, role_id, principal.tenant_id)
    keys = [(item.resource_code, item.scope_type) for item in req.scopes]
    if len({item.resource_code for item in req.scopes}) != len(req.scopes):
        raise HTTPException(400, "同一资源只能配置一个数据范围")
    now = datetime.now(timezone.utc)
    await db.execute(
        update(IAMRoleDataScope)
        .where(
            IAMRoleDataScope.tenant_id == principal.tenant_id,
            IAMRoleDataScope.role_id == role_id,
            IAMRoleDataScope.deleted_at.is_(None),
        )
        .values(deleted_at=now, updated_at=now)
    )
    for item in req.scopes:
        db.add(
            IAMRoleDataScope(
                tenant_id=principal.tenant_id,
                role_id=role_id,
                resource_code=item.resource_code,
                scope_type=item.scope_type,
                field_mask=item.field_mask,
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
        )
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.tenant_id == principal.tenant_id,
            IAMUserTenant.user_id.in_(
                select(IAMUserRole.user_id).where(
                    IAMUserRole.tenant_id == principal.tenant_id,
                    IAMUserRole.role_id == role_id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                )
            ),
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(
            perm_version=IAMUserTenant.perm_version + 1,
            updated_at=now,
        )
    )
    await write_audit(
        db,
        principal,
        "iam",
        "role_data_scopes_update",
        "iam_role",
        str(role_id),
        after={"keys": keys},
    )
    await db.commit()
    return {"ok": True}


@router.get("/users/{user_id}/data-scopes")
async def user_data_scopes(
    user_id: int,
    principal: Principal = Depends(require_permission("iam:data-scope:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    if await get_membership(db, user_id, principal.tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")
    rows = (
        await db.execute(
            select(IAMUserDataScope)
            .where(
                IAMUserDataScope.tenant_id == principal.tenant_id,
                IAMUserDataScope.user_id == user_id,
                IAMUserDataScope.deleted_at.is_(None),
            )
            .order_by(
                IAMUserDataScope.resource_code.asc(),
                IAMUserDataScope.effect.asc(),
            )
        )
    ).scalars().all()
    return [_user_data_scope_view(row) for row in rows]


@router.put("/users/{user_id}/data-scopes")
async def set_user_data_scopes(
    user_id: int,
    req: UserDataScopesUpdateRequest,
    principal: Principal = Depends(require_permission("iam:data-scope:assign")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    if await get_membership(db, user_id, principal.tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")

    keys: list[tuple[str, str]] = []
    all_org_ids: set[int] = set()
    for item in req.scopes:
        resource_code = item.resource_code.strip()
        if not resource_code:
            raise HTTPException(400, "资源编码不能为空")
        key = (resource_code, item.effect)
        if key in keys:
            raise HTTPException(400, "同一资源的 allow/deny 规则只能各配置一条")
        keys.append(key)
        org_ids = sorted(set(item.org_ids))
        if item.scope_type == "custom" and not org_ids:
            raise HTTPException(400, "自定义组织范围必须选择组织")
        if item.scope_type != "custom" and org_ids:
            raise HTTPException(400, "只有自定义组织范围可以指定 org_ids")
        all_org_ids.update(org_ids)
        effective_from = _utc(
            item.effective_from, datetime.now(timezone.utc)
        )
        effective_to = _utc(item.effective_to)
        if effective_to is not None and effective_to <= effective_from:
            raise HTTPException(400, "数据范围失效时间必须晚于生效时间")

    if all_org_ids:
        valid_org_ids = set(
            (
                await db.execute(
                    select(IAMOrg.id).where(
                        IAMOrg.id.in_(sorted(all_org_ids)),
                        IAMOrg.tenant_id == principal.tenant_id,
                        IAMOrg.status == "enabled",
                        IAMOrg.deleted_at.is_(None),
                    )
                )
            ).scalars().all()
        )
        if valid_org_ids != all_org_ids:
            raise HTTPException(400, "部分组织不存在或已停用")

    now = datetime.now(timezone.utc)
    previous = (
        await db.execute(
            select(IAMUserDataScope).where(
                IAMUserDataScope.tenant_id == principal.tenant_id,
                IAMUserDataScope.user_id == user_id,
                IAMUserDataScope.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    await db.execute(
        update(IAMUserDataScope)
        .where(
            IAMUserDataScope.tenant_id == principal.tenant_id,
            IAMUserDataScope.user_id == user_id,
            IAMUserDataScope.deleted_at.is_(None),
        )
        .values(deleted_at=now, updated_at=now)
    )
    for item in req.scopes:
        effective_from = _utc(
            item.effective_from, now
        )
        db.add(
            IAMUserDataScope(
                tenant_id=principal.tenant_id,
                user_id=user_id,
                resource_code=item.resource_code.strip(),
                scope_type=item.scope_type,
                org_ids=sorted(set(item.org_ids)),
                include_self=bool(
                    item.include_self or item.scope_type == "self"
                ),
                effect=item.effect,
                effective_from=effective_from,
                effective_to=_utc(item.effective_to),
                field_mask=item.field_mask,
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
        )
    await write_audit(
        db,
        principal,
        "iam",
        "user_data_scopes_update",
        "iam_user",
        str(user_id),
        before={
            "keys": sorted(
                (str(row.resource_code), str(row.effect))
                for row in previous
            )
        },
        after={"keys": sorted(keys)},
    )
    await db.commit()
    return {"ok": True}


@router.get("/auth/me/data-scope")
async def my_data_scope(
    resource_code: str = Query("*", min_length=1, max_length=128),
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await resolve_data_scope(db, principal, resource_code)


@router.post("/auth/me/object-permissions:batch")
async def my_object_permissions(
    req: ObjectPermissionsBatchRequest,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await resolve_object_permissions(
        db,
        principal,
        req.resource_code.strip(),
        [
            {
                "object_id": item.object_id,
                "action_code": item.action_code,
            }
            for item in req.checks
        ],
    )


@router.get("/object-grants")
async def object_grants(
    resource_code: str | None = Query(default=None, max_length=128),
    object_id: str | None = Query(default=None, max_length=256),
    subject_type: str | None = Query(
        default=None, pattern="^(user|role)$"
    ),
    subject_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_permission("iam:data-scope:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    filters = [
        IAMObjectGrant.tenant_id == principal.tenant_id,
        IAMObjectGrant.deleted_at.is_(None),
    ]
    if resource_code:
        filters.append(IAMObjectGrant.resource_code == resource_code.strip())
    if object_id:
        filters.append(IAMObjectGrant.object_id == object_id)
    if subject_type:
        filters.append(IAMObjectGrant.subject_type == subject_type)
    if subject_id:
        filters.append(IAMObjectGrant.subject_id == subject_id)
    base = select(IAMObjectGrant).where(*filters)
    total = (
        await db.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            base.order_by(
                IAMObjectGrant.resource_code.asc(),
                IAMObjectGrant.object_id.asc(),
                IAMObjectGrant.id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {
        "items": [_object_grant_view(row) for row in rows],
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
    }


@router.post("/object-grants", status_code=201)
async def create_object_grant(
    req: ObjectGrantCreateRequest,
    principal: Principal = Depends(
        require_permission("iam:data-scope:assign")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    resource_code = req.resource_code.strip()
    object_id = req.object_id.strip()
    action_code = req.action_code.strip()
    if not resource_code or not object_id or not action_code:
        raise HTTPException(400, "资源、对象和动作编码不能为空")
    if req.subject_type == "user":
        if await get_membership(
            db, req.subject_id, principal.tenant_id
        ) is None:
            raise HTTPException(404, "授权用户不属于当前租户")
    else:
        await _find_role_for_tenant(
            db, req.subject_id, principal.tenant_id
        )
    effective_from = _utc(
        req.effective_from, datetime.now(timezone.utc)
    )
    effective_to = _utc(req.effective_to)
    if effective_to is not None and effective_to <= effective_from:
        raise HTTPException(400, "授权失效时间必须晚于生效时间")
    duplicate = (
        await db.execute(
            select(IAMObjectGrant.id).where(
                IAMObjectGrant.tenant_id == principal.tenant_id,
                IAMObjectGrant.resource_code == resource_code,
                IAMObjectGrant.object_id == object_id,
                IAMObjectGrant.subject_type == req.subject_type,
                IAMObjectGrant.subject_id == req.subject_id,
                IAMObjectGrant.action_code == action_code,
                IAMObjectGrant.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(409, "该对象授权已存在")
    row = IAMObjectGrant(
        tenant_id=principal.tenant_id,
        resource_code=resource_code,
        object_id=object_id,
        subject_type=req.subject_type,
        subject_id=req.subject_id,
        action_code=action_code,
        effect=req.effect,
        effective_from=effective_from,
        effective_to=effective_to,
        created_by=principal.user_id,
        updated_by=principal.user_id,
    )
    db.add(row)
    await db.flush()
    await upsert_notification(
        db,
        principal.tenant_id,
        approver.username,
        {
            "id": f"account-upgrade-{row.id}",
            "type": "warning",
            "title": "新的账户认证申请",
            "description": (
                f"{user.display_name or user.username} 申请"
                f"{'员工' if row.requested_membership_type == 'employee' else '供应商'}"
                "认证，请及时审批。"
            ),
            "href": "/approval/pending",
            "createdAt": now_ms(),
        },
        reset_state=True,
    )
    await write_audit(
        db,
        principal,
        "iam",
        "object_grant_create",
        "iam_object_grant",
        str(row.id),
        after=_object_grant_view(row),
    )
    await db.commit()
    return _object_grant_view(row)


@router.delete("/object-grants/{grant_id}")
async def delete_object_grant(
    grant_id: int,
    principal: Principal = Depends(
        require_permission("iam:data-scope:assign")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    row = (
        await db.execute(
            select(IAMObjectGrant).where(
                IAMObjectGrant.id == grant_id,
                IAMObjectGrant.tenant_id == principal.tenant_id,
                IAMObjectGrant.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "对象授权不存在")
    before = _object_grant_view(row)
    now = datetime.now(timezone.utc)
    row.deleted_at = now
    row.updated_at = now
    row.updated_by = principal.user_id
    await write_audit(
        db,
        principal,
        "iam",
        "object_grant_revoke",
        "iam_object_grant",
        str(row.id),
        before=before,
    )
    await db.commit()
    return {"ok": True}


@router.post(
    "/notifications/send",
    status_code=201,
    response_model=AnnouncementSendResponse,
    summary="发送租户公告",
    description=(
        "先写入站内通知；sync_feishu=true 时发送飞书交互卡片，优先使用"
        "飞书通知绑定，缺失时回退到员工信息中的公司考勤机器人，再没有才跳过。"
        "指定账号可传 IAM user_uids；第三方系统可传 user_names，或直接传人事系统的"
        " employee_name（字符串或数组），由门户精确解析并持久化姓名映射。"
        "重复提交已发送草稿会幂等返回 already_sent=true，"
        "不会再次发送站内通知或飞书卡片。"
    ),
)
async def send_tenant_announcement(
    req: AnnouncementSendRequest,
    authorization: str | None = Header(default=None),
    principal: Principal = Depends(
        require_permission("portal:notification:send")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await send_announcement(
        db,
        principal,
        req,
        authorization=authorization,
    )


@router.get(
    "/notifications/sent",
    response_model=AnnouncementSentListResponse,
    summary="查询最近发送公告",
    description="返回当前租户未归档的已发送公告，包含站内人数和飞书成功、跳过、失败统计。",
)
async def sent_tenant_announcements(
    limit: int = Query(100, ge=1, le=200),
    principal: Principal = Depends(
        require_permission("portal:notification:send")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    items = await list_sent_announcements(db, principal, limit)
    return {"items": items, "total": len(items)}


@router.post(
    "/notifications/sent/{announcement_id}/archive",
    response_model=AnnouncementArchiveResponse,
    summary="归档已发送公告",
    description="将已发送公告标记为 archived，归档后不再出现在最近发送记录中。",
)
async def archive_sent_tenant_announcement(
    announcement_id: int,
    principal: Principal = Depends(
        require_permission("portal:notification:send")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await archive_announcement(db, principal, announcement_id)


@router.get(
    "/notifications/drafts",
    response_model=AnnouncementDraftListResponse,
    summary="查询公告草稿箱",
    description="返回当前管理员本人保存的未发送公告草稿。",
)
async def announcement_drafts(
    limit: int = Query(100, ge=1, le=200),
    principal: Principal = Depends(
        require_permission("portal:notification:send")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    items = await list_announcement_drafts(db, principal, limit)
    return {"items": items, "total": len(items)}


@router.post(
    "/notifications/drafts",
    status_code=201,
    response_model=AnnouncementDraftItem,
    summary="保存公告草稿",
    description="保存标题、正文、类型、链接、投递范围及是否同步飞书的草稿。",
)
async def create_announcement_draft(
    req: AnnouncementDraftRequest,
    principal: Principal = Depends(
        require_permission("portal:notification:send")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await save_announcement_draft(db, principal, req)


@router.put(
    "/notifications/drafts/{draft_id}",
    response_model=AnnouncementDraftItem,
    summary="更新公告草稿",
    description=(
        "更新未发送草稿；若浏览器仍持有已发送草稿 ID，则自动创建一份新草稿。"
    ),
)
async def update_announcement_draft(
    draft_id: int,
    req: AnnouncementDraftRequest,
    principal: Principal = Depends(
        require_permission("portal:notification:send")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await save_announcement_draft(db, principal, req, draft_id)


async def _account_upgrade_approvers(
    db: AsyncSession, tenant_id: int
) -> list[IAMUser]:
    return list(
        (
            await db.execute(
                select(IAMUser)
                .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
                .join(IAMUserRole, IAMUserRole.user_id == IAMUser.id)
                .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
                .join(IAMRolePermission, IAMRolePermission.role_id == IAMRole.id)
                .join(IAMPermission, IAMPermission.id == IAMRolePermission.permission_id)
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
                    IAMPermission.code == "iam:account-upgrade:approve",
                    IAMPermission.status == "enabled",
                    IAMPermission.deleted_at.is_(None),
                )
                .order_by(IAMUser.id.asc())
            )
        ).scalars().unique().all()
    )


async def _upgrade_request_view(
    db: AsyncSession, row: IAMAccountUpgradeRequest
) -> dict[str, Any]:
    user = await db.get(IAMUser, row.user_id)
    approver = (
        await db.get(IAMUser, row.assigned_approver_user_id)
        if row.assigned_approver_user_id
        else None
    )
    decider = await db.get(IAMUser, row.decided_by) if row.decided_by else None
    return {
        "id": int(row.id),
        "tenant_id": int(row.tenant_id),
        "user_id": int(row.user_id),
        "username": user.username if user else None,
        "display_name": user.display_name if user else None,
        "requested_membership_type": row.requested_membership_type,
        "status": row.status,
        "assigned_approver_user_id": (
            int(row.assigned_approver_user_id)
            if row.assigned_approver_user_id
            else None
        ),
        "assigned_approver_name": (
            approver.display_name or approver.username if approver else None
        ),
        "decided_by": int(row.decided_by) if row.decided_by else None,
        "decided_by_name": (
            decider.display_name or decider.username if decider else None
        ),
        "reason": row.reason,
        "decision_comment": row.decision_comment,
        "requested_at": row.requested_at,
        "decided_at": row.decided_at,
    }


@router.get("/account-upgrade/options")
async def account_upgrade_options(
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    membership = await get_membership(db, principal.user_id, principal.tenant_id)
    approvers = await _account_upgrade_approvers(db, principal.tenant_id)
    return {
        "membership_type": membership.membership_type if membership else None,
        "can_request": bool(
            membership
            and membership.membership_type == "guest"
            and not principal.is_platform_admin
        ),
        "requested_types": [
            {"value": "employee", "label": "认证员工"},
            {"value": "supplier", "label": "认证供应商"},
        ],
        "approver_count": len(approvers),
    }


@router.get("/account-upgrade/requests/me")
async def my_account_upgrade_requests(
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        (
            await db.execute(
                select(IAMAccountUpgradeRequest)
                .where(
                    IAMAccountUpgradeRequest.tenant_id == principal.tenant_id,
                    IAMAccountUpgradeRequest.user_id == principal.user_id,
                )
                .order_by(IAMAccountUpgradeRequest.requested_at.desc())
                .limit(20)
            )
        ).scalars().all()
    )
    return {
        "items": [await _upgrade_request_view(db, row) for row in rows],
        "total": len(rows),
    }


@router.post("/account-upgrade/requests", status_code=201)
async def create_account_upgrade_request(
    req: AccountUpgradeRequestCreate,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(IAMUser, principal.user_id)
    membership = await get_membership(db, principal.user_id, principal.tenant_id)
    if user is None or user.deleted_at is not None or user.status != "active":
        raise HTTPException(403, "账号状态不可提交申请")
    if user.user_type != "person":
        raise HTTPException(400, "系统账号或接口账号不能提交认证申请")
    if membership is None:
        raise HTTPException(403, "当前租户成员关系无效")
    if membership.membership_type != "guest":
        raise HTTPException(409, "只有访客可以提交员工或供应商认证申请")
    pending = (
        await db.execute(
            select(IAMAccountUpgradeRequest.id).where(
                IAMAccountUpgradeRequest.tenant_id == principal.tenant_id,
                IAMAccountUpgradeRequest.user_id == principal.user_id,
                IAMAccountUpgradeRequest.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if pending:
        raise HTTPException(409, "已有待审批申请，请勿重复提交")

    approvers = await _account_upgrade_approvers(db, principal.tenant_id)
    approvers = [item for item in approvers if int(item.id) != principal.user_id]
    if not approvers:
        raise HTTPException(503, "当前租户没有可用审批人")
    approver = secrets.choice(approvers)
    row = IAMAccountUpgradeRequest(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        requested_membership_type=req.requested_membership_type,
        status="pending",
        assigned_approver_user_id=approver.id,
        reason=req.reason,
    )
    db.add(row)
    await db.flush()
    await write_audit(
        db,
        principal,
        "iam",
        "account_upgrade_request",
        "iam_account_upgrade_request",
        str(row.id),
        after={
            "requested_membership_type": req.requested_membership_type,
            "assigned_approver_user_id": int(approver.id),
        },
    )
    await db.commit()
    return await _upgrade_request_view(db, row)


@router.get("/account-upgrade/requests")
async def list_account_upgrade_requests(
    status_filter: str = Query("pending", alias="status"),
    principal: Principal = Depends(
        require_permission("iam:account-upgrade:read")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    filters = [IAMAccountUpgradeRequest.tenant_id == principal.tenant_id]
    if status_filter:
        filters.append(IAMAccountUpgradeRequest.status == status_filter)
    rows = list(
        (
            await db.execute(
                select(IAMAccountUpgradeRequest)
                .where(*filters)
                .order_by(IAMAccountUpgradeRequest.requested_at.asc())
            )
        ).scalars().all()
    )
    return {
        "items": [await _upgrade_request_view(db, row) for row in rows],
        "total": len(rows),
    }


@router.post("/account-upgrade/requests/{request_id}/decision")
async def decide_account_upgrade_request(
    request_id: int,
    req: AccountUpgradeDecision,
    principal: Principal = Depends(
        require_permission("iam:account-upgrade:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(IAMAccountUpgradeRequest, request_id)
    if (
        row is None
        or row.tenant_id != principal.tenant_id
        or row.status != "pending"
    ):
        raise HTTPException(404, "待审批申请不存在")
    if row.user_id == principal.user_id:
        raise HTTPException(400, "不能审批自己的申请")
    now = datetime.now(timezone.utc)
    row.status = "approved" if req.approved else "rejected"
    row.decided_by = principal.user_id
    row.decided_at = now
    row.decision_comment = req.comment
    row.updated_at = now
    if req.approved:
        membership = await get_membership(
            db, int(row.user_id), int(row.tenant_id)
        )
        if membership is None:
            raise HTTPException(409, "申请人的租户成员关系已失效")
        membership.membership_type = row.requested_membership_type
        membership.perm_version = int(membership.perm_version or 0) + 1
        membership.updated_at = now
        target_code = (
            "employee"
            if row.requested_membership_type == "employee"
            else "supplier"
        )
        baseline_roles = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.tenant_id == row.tenant_id,
                    IAMRole.role_code.in_(BASELINE_ROLE_CODES),
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        target_role = next(
            (role for role in baseline_roles if role.role_code == target_code),
            None,
        )
        if target_role is None:
            raise HTTPException(409, f"目标基础角色 {target_code} 不存在")
        other_role_ids = [
            int(role.id)
            for role in baseline_roles
            if int(role.id) != int(target_role.id)
        ]
        if other_role_ids:
            await db.execute(
                update(IAMUserRole)
                .where(
                    IAMUserRole.user_id == row.user_id,
                    IAMUserRole.tenant_id == row.tenant_id,
                    IAMUserRole.role_id.in_(other_role_ids),
                    IAMUserRole.deleted_at.is_(None),
                )
                .values(deleted_at=now, status="revoked", updated_at=now)
            )
        existing = (
            await db.execute(
                select(IAMUserRole).where(
                    IAMUserRole.user_id == row.user_id,
                    IAMUserRole.tenant_id == row.tenant_id,
                    IAMUserRole.role_id == target_role.id,
                )
                .order_by(
                    IAMUserRole.deleted_at.is_(None).desc(),
                    IAMUserRole.id.desc(),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                IAMUserRole(
                    tenant_id=row.tenant_id,
                    user_id=row.user_id,
                    role_id=target_role.id,
                    grant_source="workflow",
                    grant_reason=f"account upgrade request {row.id}",
                    status="active",
                )
            )
        else:
            existing.status = "active"
            existing.deleted_at = None
            existing.grant_source = "workflow"
            existing.grant_reason = f"account upgrade request {row.id}"
            existing.updated_at = now
    await write_audit(
        db,
        principal,
        "iam",
        "account_upgrade_decision",
        "iam_account_upgrade_request",
        str(row.id),
        after={
            "approved": req.approved,
            "requested_membership_type": row.requested_membership_type,
            "requester_user_id": int(row.user_id),
        },
    )
    await db.commit()
    return await _upgrade_request_view(db, row)


# ---------------------------------------------------------------------------
# Management API
# ---------------------------------------------------------------------------
@router.get("/users")
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str = "",
    principal: Principal = Depends(require_permission("iam:user:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    scope = await resolve_data_scope(db, principal, "iam:user")
    filters = [
        IAMUser.deleted_at.is_(None),
        IAMUserTenant.tenant_id == principal.tenant_id,
        IAMUserTenant.deleted_at.is_(None),
    ]
    # Tenant/all is a membership-wide grant. Do not require iam_user_org,
    # because imported users may not have an organization assignment yet.
    if scope.get("scope_type") not in {"tenant", "all"}:
        scope_predicates = []
        if scope.get("include_self"):
            scope_predicates.append(IAMUser.id == principal.user_id)
        scoped_org_ids = scope.get("org_ids") or []
        if scoped_org_ids:
            scope_predicates.append(
                or_(
                    IAMUserTenant.primary_org_id.in_(scoped_org_ids),
                    IAMUser.id.in_(
                        select(IAMUserOrg.user_id).where(
                            IAMUserOrg.tenant_id == principal.tenant_id,
                            IAMUserOrg.org_id.in_(scoped_org_ids),
                            IAMUserOrg.deleted_at.is_(None),
                        )
                    ),
                )
            )
        filters.append(
            or_(*scope_predicates) if scope_predicates else false()
        )
    if keyword.strip():
        like = f"%{keyword.strip()}%"
        filters.append(
            or_(
                IAMUser.username.ilike(like),
                IAMUser.display_name.ilike(like),
                IAMUser.email.ilike(like),
            )
        )
    base = select(IAMUser).join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id).where(*filters)
    total = (
        await db.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            base.order_by(
                case(
                    (func.lower(IAMUser.username) == "admin", 0),
                    (func.lower(IAMUser.username) == "zzy", 1),
                    else_=2,
                ),
                IAMUser.id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = []
    for row in rows:
        membership = await get_membership(
            db, int(row.id), principal.tenant_id
        )
        item = {
            **_user_view(
                row,
                await _roles_for_user(db, int(row.id), principal.tenant_id),
            ),
            "membership_type": membership.membership_type if membership else None,
        }
        if item.get("email") and scope.get("field_mask", {}).get("email"):
            local, _, domain = str(item["email"]).partition("@")
            item["email"] = (
                f"{local[:2]}***@{domain}" if domain else "***"
            )
        items.append(item)
    return {
        "items": items,
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (int(total or 0) + page_size - 1) // page_size),
    }


@router.post("/users")
async def create_user(
    req: UserCreateRequest,
    principal: Principal = Depends(require_permission("iam:user:create")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    username = validate_username(req.username)
    validate_new_password(req.password)
    policy = await get_security_policy(db, principal.tenant_id)
    try:
        validate_password_for_policy(req.password, policy)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if (
        await db.execute(
            select(IAMUser.id).where(
                IAMUser.username == username,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none():
        raise HTTPException(409, f"用户名 '{username}' 已存在")
    email = str(req.email).strip() if req.email else None
    try:
        await ensure_email_available(db, email)
    except IAMError as exc:
        _raise(exc)
        raise AssertionError("unreachable")
    tenant_id = principal.tenant_id
    user = IAMUser(
        tenant_id=0,
        username=username,
        display_name=req.display_name,
        email=email,
        user_type="person",
        status=req.status,
        password_hash=hash_password(req.password),
        password_alg="bcrypt",
        password_expires_at=password_expiration(policy),
        must_change_password=True,
    )
    db.add(user)
    await db.flush()
    membership = IAMUserTenant(
        tenant_id=tenant_id,
        user_id=user.id,
        membership_type=req.membership_type,
        is_default=True,
        perm_version=1,
        status="active",
        source="manual",
    )
    db.add(membership)
    await db.flush()
    roles = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.id.in_(req.role_ids or []),
                IAMRole.tenant_id == tenant_id,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalars().all() if req.role_ids else []
    if any(role.role_code == "admin" for role in roles):
        raise HTTPException(403, "系统管理员角色只能由 admin 账户持有")
    baseline_code = baseline_role_code(req.membership_type)
    baseline = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == tenant_id,
                IAMRole.role_code == baseline_code,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if baseline_code and baseline is None:
        raise HTTPException(500, f"缺少基础角色 {baseline_code}")
    roles = [
        role
        for role in roles
        if role.role_code not in BASELINE_ROLE_CODES
        or role.role_code == baseline_code
    ]
    if baseline is not None and all(int(role.id) != int(baseline.id) for role in roles):
        roles.append(baseline)
    for role in roles:
        db.add(
            IAMUserRole(
                tenant_id=tenant_id,
                user_id=user.id,
                role_id=role.id,
                grant_source="manual",
                status="active",
            )
        )
    await db.flush()
    await sync_user_and_roles(db, user)
    await create_onboarding_guide(db, tenant_id, username)
    await write_audit(db, principal, "iam", "user_create", "iam_user", str(user.id))
    await db.commit()
    return {
        **_user_view(
            user, await _roles_for_user(db, int(user.id), tenant_id)
        ),
        "membership_type": membership.membership_type,
    }


@router.patch("/users/{user_id}")
async def update_user(
    user_id: int,
    req: UserUpdateRequest,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    is_super = principal.is_platform_admin or principal.has_permission("*")
    required_permissions = []
    if any(
        value is not None
        for value in (req.display_name, req.email)
    ):
        required_permissions.append("iam:user:update")
    if req.status is not None:
        required_permissions.append("iam:user:disable")
    if req.password:
        required_permissions.append("iam:user:reset-password")
    if (
        required_permissions
        and not is_super
        and not all(
            principal.has_permission(code)
            for code in required_permissions
        )
    ):
        raise HTTPException(
            403,
            "权限不足：" + "、".join(required_permissions),
        )
    user = await db.get(IAMUser, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(404, "用户不存在")
    if await get_membership(db, user_id, principal.tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")
    before = _user_view(user)
    if req.display_name is not None:
        user.display_name = req.display_name.strip() or None
    if req.email is not None:
        email = str(req.email).strip() or None
        try:
            await ensure_email_available(db, email, int(user.id))
        except IAMError as exc:
            _raise(exc)
            raise AssertionError("unreachable")
        user.email = email
    if req.status is not None:
        user.status = req.status
        if req.status != "active":
            await revoke_all_user_sessions(db, user.id, "admin_disabled")
    if req.password:
        policy = await get_security_policy(db, principal.tenant_id)
        try:
            validate_password_for_policy(req.password, policy)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        user.password_hash = hash_password(req.password)
        user.password_changed_at = datetime.now(timezone.utc)
        user.password_expires_at = password_expiration(policy)
        user.must_change_password = True
        await revoke_all_user_sessions(db, user.id, "admin_password_reset")
    user.updated_at = datetime.now(timezone.utc)
    await sync_user_and_roles(db, user)
    await write_audit(
        db,
        principal,
        "iam",
        "user_update",
        "iam_user",
        str(user.id),
        before=before,
        after=_user_view(user),
    )
    await db.commit()
    return _user_view(user, await _roles_for_user(db, int(user.id), principal.tenant_id))


@router.put("/users/{user_id}/roles")
async def set_user_roles(
    user_id: int,
    req: RoleIdsRequest,
    principal: Principal = Depends(require_permission("iam:role:assign")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(IAMUser, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(404, "用户不存在")
    membership = await get_membership(db, user_id, principal.tenant_id)
    if membership is None:
        raise HTTPException(404, "用户不属于当前租户")
    roles = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.id.in_(req.role_ids or []),
                IAMRole.tenant_id == principal.tenant_id,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalars().all() if req.role_ids else []
    if len(roles) != len(set(req.role_ids)):
        raise HTTPException(400, "部分角色不存在或不属于当前租户")
    if int(user.id) == int(principal.user_id):
        raise HTTPException(403, "不能修改当前账号自身的角色")
    if any(role.role_code == "admin" for role in roles):
        if principal.username.lower() != "admin" or user.username.lower() != "admin":
            raise HTTPException(
                403,
                "系统管理员角色只能分配给 admin 账户，且只能由 admin 操作",
            )
    baseline_code = baseline_role_code(membership.membership_type)
    if baseline_code:
        baseline = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.tenant_id == principal.tenant_id,
                    IAMRole.role_code == baseline_code,
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if baseline is None:
            raise HTTPException(500, f"缺少基础角色 {baseline_code}")
        roles = [
            role
            for role in roles
            if role.role_code not in BASELINE_ROLE_CODES
            or role.role_code == baseline_code
        ]
        if all(int(role.id) != int(baseline.id) for role in roles):
            roles.append(baseline)
    now = datetime.now(timezone.utc)
    await db.execute(
        update(IAMUserRole)
        .where(
            IAMUserRole.user_id == user.id,
            IAMUserRole.tenant_id == principal.tenant_id,
            IAMUserRole.deleted_at.is_(None),
        )
        .values(deleted_at=now, status="revoked", updated_at=now)
    )
    for role in roles:
        db.add(
            IAMUserRole(
                tenant_id=principal.tenant_id,
                user_id=user.id,
                role_id=role.id,
                grant_source="manual",
                status="active",
            )
        )
    await db.flush()
    await sync_user_and_roles(db, user)
    await write_audit(db, principal, "iam", "user_roles_update", "iam_user", str(user.id))
    await db.commit()
    return _user_view(user, await _roles_for_user(db, int(user.id), principal.tenant_id))


@router.delete("/users/{user_id}/membership")
async def unbind_user_membership(
    user_id: int,
    principal: Principal = Depends(require_permission("iam:user:delete")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Remove only the current-tenant membership; keep the global account."""
    user = await db.get(IAMUser, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(404, "用户不存在")
    if user.id == principal.user_id:
        raise HTTPException(400, "不能解绑当前登录账号")
    if await get_membership(db, user_id, principal.tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")
    await unbind_user_from_tenant(db, user_id, principal.tenant_id)
    await sync_user_and_roles(db, user)
    await write_audit(
        db,
        principal,
        "iam",
        "user_tenant_unbind",
        "iam_user",
        str(user.id),
        after={"tenant_id": principal.tenant_id},
    )
    await db.commit()
    return {"ok": True, "tenant_id": principal.tenant_id}


@router.delete("/users/{user_id}")
async def permanently_delete_user(
    user_id: int,
    principal: Principal = Depends(require_permission("iam:user:purge")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """Permanently close the account and remove it from every tenant."""
    user = await db.get(IAMUser, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(404, "用户不存在")
    if user.id == principal.user_id:
        raise HTTPException(400, "不能删除当前登录账号")
    if await get_membership(db, int(user.id), principal.tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")
    await purge_user_account(db, user)
    await sync_user_and_roles(db, user)
    await write_audit(
        db, principal, "iam", "user_purge", "iam_user", str(user.id)
    )
    await db.commit()
    return {"ok": True}


@router.get("/roles")
async def list_roles(
    principal: Principal = Depends(require_permission("iam:role:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(IAMRole)
            .where(IAMRole.tenant_id == principal.tenant_id, IAMRole.deleted_at.is_(None))
            .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).scalars().all()
    return [_role_view(row) for row in rows]


@router.post("/roles")
async def create_role(
    req: RoleCreateRequest,
    principal: Principal = Depends(require_permission("iam:role:create")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    exists = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == principal.tenant_id,
                or_(IAMRole.role_code == req.role_code, IAMRole.role_name == req.role_name),
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(409, "角色编码或名称已存在")
    role = IAMRole(
        tenant_id=principal.tenant_id,
        role_code=req.role_code,
        role_name=req.role_name,
        role_type=req.role_type,
        scope_level=req.scope_level,
        status="enabled",
    )
    db.add(role)
    await db.flush()
    if role.role_code not in {
        "admin",
        "employee",
        "guest",
        "supplier",
        "executive",
    }:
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
                )
            )
    await write_audit(db, principal, "iam", "role_create", "iam_role", str(role.id))
    await db.commit()
    return _role_view(role)


@router.patch("/roles/{role_id}")
async def update_role(
    role_id: int,
    req: RoleUpdateRequest,
    principal: Principal = Depends(require_permission("iam:role:update")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    role = await db.get(IAMRole, role_id)
    if role is None or role.deleted_at is not None:
        raise HTTPException(404, "角色不存在")
    if req.role_name is not None:
        role.role_name = req.role_name
    if req.description is not None:
        role.description = req.description
    if req.status is not None:
        role.status = req.status
    await write_audit(db, principal, "iam", "role_update", "iam_role", str(role.id))
    await db.commit()
    return _role_view(role)


@router.delete("/roles/{role_id}")
async def delete_role(
    role_id: int,
    principal: Principal = Depends(require_permission("iam:role:delete")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    role = await db.get(IAMRole, role_id)
    if role is None or role.deleted_at is not None:
        raise HTTPException(404, "角色不存在")
    if role.is_system:
        raise HTTPException(400, "系统角色不可删除")
    role.deleted_at = datetime.now(timezone.utc)
    role.status = "disabled"
    await write_audit(db, principal, "iam", "role_delete", "iam_role", str(role.id))
    await db.commit()
    return {"ok": True}


@router.get("/permissions")
async def list_permissions(
    _: Principal = Depends(require_permission("iam:permission:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(IAMPermission)
            .where(IAMPermission.deleted_at.is_(None), IAMPermission.status == "enabled")
            .order_by(IAMPermission.module_code.asc(), IAMPermission.sort_order.asc(), IAMPermission.code.asc())
        )
    ).scalars().all()
    return [
        {
            "id": int(row.id),
            "code": row.code,
            "name": row.perm_name,
            "type": row.perm_type,
            "module": row.module_code,
            "is_system": bool(row.is_system),
        }
        for row in rows
    ]


def _add_duration(
    start: datetime, value: int, unit: str
) -> datetime:
    if unit == "hour":
        return start + timedelta(hours=value)
    if unit == "day":
        return start + timedelta(days=value)
    months = value * (12 if unit == "year" else 1)
    total_month = start.year * 12 + start.month - 1 + months
    year, month_index = divmod(total_month, 12)
    month = month_index + 1
    day = min(start.day, monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


async def _active_import_exemption(
    db: AsyncSession, principal: Principal, app_code: str
) -> IAMPermissionImportExemption | None:
    now = datetime.now(timezone.utc)
    return (
        await db.execute(
            select(IAMPermissionImportExemption)
            .where(
                IAMPermissionImportExemption.tenant_id == principal.tenant_id,
                IAMPermissionImportExemption.user_id == principal.user_id,
                IAMPermissionImportExemption.revoked_at.is_(None),
                IAMPermissionImportExemption.starts_at <= now,
                IAMPermissionImportExemption.expires_at > now,
                or_(
                    IAMPermissionImportExemption.app_code.is_(None),
                    IAMPermissionImportExemption.app_code == app_code,
                ),
            )
            .order_by(
                IAMPermissionImportExemption.app_code.is_(None).asc(),
                IAMPermissionImportExemption.expires_at.desc(),
            )
            .limit(1)
        )
    ).scalar_one_or_none()


@router.post("/permissions/import")
async def import_permissions(
    req: PermissionImportRequest,
    response: Response,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    has_direct_import = principal.has_permission("iam:permission:assign")
    if not has_direct_import and not principal.has_permission("iam:permission:read"):
        raise HTTPException(403, "需要权限查看或权限配置权限")
    try:
        manifest = parse_permission_manifest(req.content, req.format)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    registered_app = (
        await db.execute(
            select(App).where(
                App.tenant_id == principal.tenant_id,
                func.lower(App.app_code) == manifest.app_code,
            )
        )
    ).scalar_one_or_none()
    errors = list(manifest.errors)
    if registered_app is None:
        errors.append(
            f"app_code '{manifest.app_code}' 尚未注册："
            "请先到应用管理注册应用并填写相同的应用编码"
        )
    exemption = await _active_import_exemption(
        db, principal, manifest.app_code
    )
    can_import = has_direct_import or exemption is not None

    codes = [item.code for item in manifest.permissions]
    existing_rows = (
        await db.execute(
            select(IAMPermission).where(
                IAMPermission.code.in_(codes),
                IAMPermission.deleted_at.is_(None),
            )
        )
    ).scalars().all() if codes else []
    existing = {str(row.code): row for row in existing_rows}

    preview: list[dict[str, Any]] = []
    create_rows: list[IAMPermission] = []
    update_rows: list[tuple[IAMPermission, Any]] = []
    unchanged = 0
    for item in manifest.permissions:
        row = existing.get(item.code)
        if row is not None and row.is_system:
            errors.append(f"{item.code}：系统内置权限不可通过导入修改")
            continue
        if row is None:
            record = IAMPermission(
                tenant_id=0,
                code=item.code,
                perm_name=item.name,
                perm_type=item.perm_type,
                module_code=item.module,
                resource_code=item.resource,
                action_code=item.action,
                http_method=item.http_method,
                path_pattern=item.path_pattern,
                is_wildcard=any(part == "*" for part in item.code.split(":")),
                is_system=False,
                sort_order=item.sort_order,
                description=item.description,
                status="enabled",
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            create_rows.append(record)
            preview.append(
                {
                    "code": item.code,
                    "name": item.name,
                    "module": item.module,
                    "action": "create",
                }
            )
            continue
        changed = (
            str(row.perm_name) != item.name
            or (row.description or None) != item.description
        )
        if changed:
            update_rows.append((row, item))
            preview.append(
                {
                    "code": item.code,
                    "name": item.name,
                    "module": item.module,
                    "action": "update",
                }
            )
        else:
            unchanged += 1

    result = {
        "ok": not errors,
        "dry_run": req.dry_run,
        "app_code": manifest.app_code,
        "app_name": (
            registered_app.name if registered_app is not None else manifest.app_name
        ),
        "app_registered": registered_app is not None,
        "app_enabled": bool(registered_app.enabled) if registered_app else False,
        "app_id": int(registered_app.id) if registered_app else None,
        "can_import": can_import,
        "approval_required": not can_import,
        "import_access": (
            "assign"
            if has_direct_import
            else "exemption"
            if exemption is not None
            else "approval"
        ),
        "exemption_expires_at": (
            exemption.expires_at if exemption is not None else None
        ),
        "summary": {
            "total": len(manifest.permissions),
            "create": len(create_rows),
            "update": len(update_rows),
            "unchanged": unchanged,
            "errors": len(errors),
        },
        "items": preview,
        "errors": errors,
    }
    if errors or req.dry_run:
        return result

    if not can_import:
        try:
            approver = await select_permission_approver(db, principal)
            if approver is None:
                raise HTTPException(503, "当前租户没有可用的权限审批人")
            approval = await submit_permission_import_approval(
                principal,
                approver,
                app_code=manifest.app_code,
                app_name=(
                    registered_app.name
                    if registered_app is not None
                    else manifest.app_name
                ),
                content=req.content,
                format=req.format,
                summary=result["summary"],
            )
        except FlowServiceError as exc:
            raise HTTPException(503, str(exc)) from exc
        await write_audit(
            db,
            principal,
            "iam",
            "permission_import_request",
            "iam_permission",
            manifest.app_code,
            after={
                "approval": approval,
                "summary": result["summary"],
            },
        )
        await db.commit()
        response.status_code = 202
        result["ok"] = True
        result["approval_submitted"] = True
        result["approval"] = approval
        return result

    for record in create_rows:
        db.add(record)
    for row, item in update_rows:
        row.perm_name = item.name
        row.description = item.description
        row.updated_by = principal.user_id
    await db.flush()
    await write_audit(
        db,
        principal,
        "iam",
        "permission_import",
        "iam_permission",
        manifest.app_code,
        after={
            "app_name": registered_app.name if registered_app else manifest.app_name,
            "app_code": manifest.app_code,
            "create": len(create_rows),
            "update": len(update_rows),
            "unchanged": unchanged,
        },
    )
    await db.commit()
    result["ok"] = True
    result["approval_submitted"] = False
    return result


@router.get("/permissions/import-requests")
async def list_permission_import_requests(
    principal: Principal = Depends(
        require_permission("iam:permission:assign")
    ),
) -> dict[str, Any]:
    try:
        items = await pending_permission_import_tasks()
    except FlowServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"items": items, "total": len(items)}


@router.post("/permissions/import-requests/{task_id}/decision")
async def decide_permission_import_request(
    task_id: str,
    req: PermissionImportDecision,
    principal: Principal = Depends(
        require_permission("iam:permission:assign")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        tasks = await pending_permission_import_tasks()
    except FlowServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    task = next((item for item in tasks if item["task_id"] == task_id), None)
    if task is None:
        raise HTTPException(404, "待审批的权限导入申请不存在")

    import_result: dict[str, Any] | None = None
    if req.approved:
        import_result = await import_permissions(
            PermissionImportRequest(
                content=str(task.get("content") or ""),
                format=task.get("format") or "auto",
                dry_run=False,
            ),
            Response(),
            principal,
            db,
        )
        if not import_result.get("ok"):
            raise HTTPException(409, "权限导入校验失败，审批未提交")

    try:
        decision = await act_on_permission_import_task(
            task_id,
            principal,
            approved=req.approved,
            comment=req.comment,
        )
    except FlowServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    await write_audit(
        db,
        principal,
        "iam",
        "permission_import_decision",
        "iam_permission",
        task.get("app_code"),
        after={
            "approved": req.approved,
            "comment": req.comment,
            "task_id": task_id,
            "import_summary": (
                import_result.get("summary") if import_result else None
            ),
        },
    )
    await db.commit()
    return {
        "ok": True,
        "approved": req.approved,
        "decision": decision,
        "import": import_result,
    }


async def _import_exemption_view(
    db: AsyncSession,
    row: IAMPermissionImportExemption,
) -> dict[str, Any]:
    user = await db.get(IAMUser, row.user_id)
    grantor = await db.get(IAMUser, row.granted_by) if row.granted_by else None
    now = datetime.now(timezone.utc)
    if row.revoked_at is not None:
        status = "revoked"
    elif row.expires_at <= now:
        status = "expired"
    elif row.starts_at > now:
        status = "scheduled"
    else:
        status = "active"
    return {
        "id": int(row.id),
        "tenant_id": int(row.tenant_id),
        "user_id": int(row.user_id),
        "username": user.username if user else None,
        "display_name": user.display_name if user else None,
        "app_code": row.app_code,
        "scope": row.app_code or "all",
        "reason": row.reason,
        "granted_by": int(row.granted_by) if row.granted_by else None,
        "granted_by_name": (
            (grantor.display_name or grantor.username) if grantor else None
        ),
        "starts_at": row.starts_at,
        "expires_at": row.expires_at,
        "revoked_at": row.revoked_at,
        "remaining_seconds": (
            max(0, int((row.expires_at - now).total_seconds()))
            if status == "active"
            else 0
        ),
        "status": status,
    }


@router.get("/permission-import-exemptions")
async def list_permission_import_exemptions(
    include_expired: bool = Query(False),
    principal: Principal = Depends(
        require_permission("iam:permission-import-exemption:read")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    filters = [IAMPermissionImportExemption.tenant_id == principal.tenant_id]
    if not include_expired:
        filters.extend(
            [
                IAMPermissionImportExemption.revoked_at.is_(None),
                IAMPermissionImportExemption.expires_at > func.now(),
            ]
        )
    rows = list(
        (
            await db.execute(
                select(IAMPermissionImportExemption)
                .where(*filters)
                .order_by(
                    IAMPermissionImportExemption.created_at.desc()
                )
                .limit(300)
            )
        ).scalars().all()
    )
    return {
        "items": [
            await _import_exemption_view(db, row) for row in rows
        ],
        "total": len(rows),
    }


@router.post(
    "/permission-import-exemptions",
    status_code=201,
)
async def grant_permission_import_exemption(
    req: PermissionImportExemptionGrant,
    principal: Principal = Depends(
        require_permission("iam:permission-import-exemption:assign")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if (
        req.user_id == principal.user_id
        and not principal.is_platform_admin
        and not principal.has_permission("*")
    ):
        raise HTTPException(403, "不能给自己授予免审权")
    target = await db.get(IAMUser, req.user_id)
    membership = await get_membership(
        db, req.user_id, principal.tenant_id
    )
    if (
        target is None
        or target.deleted_at is not None
        or target.status != "active"
        or membership is None
    ):
        raise HTTPException(404, "目标用户不存在或不属于当前租户")
    if req.app_code:
        app_exists = (
            await db.execute(
                select(App.id).where(
                    App.tenant_id == principal.tenant_id,
                    func.lower(App.app_code) == req.app_code
                )
            )
        ).scalar_one_or_none()
        if app_exists is None:
            raise HTTPException(400, "应用编码尚未注册")
    now = datetime.now(timezone.utc)
    expires_at = _add_duration(
        now, req.duration_value, req.duration_unit
    )
    if expires_at > _add_duration(now, 10, "year"):
        raise HTTPException(400, "免审有效期最长 10 年")
    scope_condition = (
        IAMPermissionImportExemption.app_code.is_(None)
        if req.app_code is None
        else IAMPermissionImportExemption.app_code == req.app_code
    )
    await db.execute(
        update(IAMPermissionImportExemption)
        .where(
            IAMPermissionImportExemption.tenant_id == principal.tenant_id,
            IAMPermissionImportExemption.user_id == req.user_id,
            scope_condition,
            IAMPermissionImportExemption.revoked_at.is_(None),
            IAMPermissionImportExemption.expires_at > now,
        )
        .values(revoked_at=now, revoked_by=principal.user_id)
    )
    row = IAMPermissionImportExemption(
        tenant_id=principal.tenant_id,
        user_id=req.user_id,
        app_code=req.app_code,
        granted_by=principal.user_id,
        reason=req.reason,
        starts_at=now,
        expires_at=expires_at,
    )
    db.add(row)
    await db.flush()
    await write_audit(
        db,
        principal,
        "iam",
        "permission_import_exemption_grant",
        "iam_permission_import_exemption",
        str(row.id),
        after={
            "user_id": req.user_id,
            "app_code": req.app_code,
            "expires_at": expires_at.isoformat(),
            "reason": req.reason,
        },
    )
    await db.commit()
    return await _import_exemption_view(db, row)


@router.delete("/permission-import-exemptions/{exemption_id}")
async def revoke_permission_import_exemption(
    exemption_id: int,
    principal: Principal = Depends(
        require_permission("iam:permission-import-exemption:assign")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    row = await db.get(IAMPermissionImportExemption, exemption_id)
    if (
        row is None
        or row.tenant_id != principal.tenant_id
        or row.revoked_at is not None
    ):
        raise HTTPException(404, "免审授权不存在")
    row.revoked_at = datetime.now(timezone.utc)
    row.revoked_by = principal.user_id
    await write_audit(
        db,
        principal,
        "iam",
        "permission_import_exemption_revoke",
        "iam_permission_import_exemption",
        str(row.id),
    )
    await db.commit()
    return {"ok": True}


@router.get("/roles/{role_id}/permissions")
async def role_permissions(
    role_id: int,
    principal: Principal = Depends(require_permission("iam:permission:read")),
    db: AsyncSession = Depends(get_db),
) -> list[int]:
    rows = await db.execute(
        select(IAMRolePermission.permission_id).where(
            IAMRolePermission.role_id == role_id,
            IAMRolePermission.tenant_id == principal.tenant_id,
            IAMRolePermission.deleted_at.is_(None),
        )
    )
    return [int(row[0]) for row in rows.all()]


@router.put("/roles/{role_id}/permissions")
async def set_role_permissions(
    role_id: int,
    req: PermissionIdsRequest,
    principal: Principal = Depends(require_permission("iam:permission:assign")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    role = await db.get(IAMRole, role_id)
    if role is None or role.tenant_id != principal.tenant_id or role.deleted_at is not None:
        raise HTTPException(404, "角色不存在")
    if role.role_code == "admin":
        raise HTTPException(400, "admin 角色天然拥有全部权限，无需配置")
    permission_rows = (
        await db.execute(
            select(IAMPermission.id, IAMPermission.code).where(
                IAMPermission.id.in_(req.permission_ids or []),
                IAMPermission.deleted_at.is_(None),
            )
        )
    ).all() if req.permission_ids else []
    valid = [int(row.id) for row in permission_rows]
    if len(valid) != len(set(req.permission_ids)):
        raise HTTPException(400, "部分权限不存在")
    is_super = principal.is_platform_admin or principal.has_permission("*")
    sensitive = {
        "*",
        "iam:permission:assign",
        "iam:tenant:manage",
        "iam:tenant:delete",
        "iam:data-scope:assign",
        "iam:role:assign",
    }
    requested_codes = {str(row.code) for row in permission_rows}
    if not is_super and requested_codes & sensitive:
        raise HTTPException(403, "只有平台管理员可以分配敏感权限")
    if not is_super:
        own_role = (
            await db.execute(
                select(IAMUserRole.id).where(
                    IAMUserRole.tenant_id == principal.tenant_id,
                    IAMUserRole.user_id == principal.user_id,
                    IAMUserRole.role_id == role.id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                ).limit(1)
            )
        ).scalar_one_or_none()
        if own_role is not None:
            raise HTTPException(403, "不能修改当前账号自身角色的权限")
    now = datetime.now(timezone.utc)
    await db.execute(
        update(IAMRolePermission)
        .where(
            IAMRolePermission.role_id == role.id,
            IAMRolePermission.tenant_id == principal.tenant_id,
            IAMRolePermission.deleted_at.is_(None),
        )
        .values(deleted_at=now, updated_at=now)
    )
    for permission_id in valid:
        db.add(
            IAMRolePermission(
                tenant_id=principal.tenant_id,
                role_id=role.id,
                permission_id=permission_id,
                effect="allow",
            )
        )
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.tenant_id == principal.tenant_id,
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(
            perm_version=IAMUserTenant.perm_version + 1,
            updated_at=datetime.now(timezone.utc),
        )
    )
    await write_audit(db, principal, "iam", "role_permissions_update", "iam_role", str(role.id))
    await db.commit()
    return {"ok": True}


async def _find_role_for_tenant(
    db: AsyncSession, role_id: int, tenant_id: int
) -> IAMRole:
    role = await db.get(IAMRole, role_id)
    if (
        role is None
        or int(role.tenant_id) != tenant_id
        or role.deleted_at is not None
    ):
        raise HTTPException(404, "角色不存在")
    return role


@router.get("/roles/{role_id}/inherits")
async def role_inherits(
    role_id: int,
    principal: Principal = Depends(require_permission("iam:role:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await _find_role_for_tenant(db, role_id, principal.tenant_id)
    rows = (
        await db.execute(
            select(IAMRole)
            .join(
                IAMRoleInherit,
                IAMRoleInherit.inherits_role_id == IAMRole.id,
            )
            .where(
                IAMRoleInherit.tenant_id == principal.tenant_id,
                IAMRoleInherit.role_id == role_id,
                IAMRoleInherit.deleted_at.is_(None),
                IAMRole.deleted_at.is_(None),
            )
            .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).scalars().all()
    return [_role_view(row) for row in rows]


@router.put("/roles/{role_id}/inherits")
async def set_role_inherits(
    role_id: int,
    req: RoleInheritRequest,
    principal: Principal = Depends(require_permission("iam:role:update")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _find_role_for_tenant(db, role_id, principal.tenant_id)
    parent_ids = set(req.inherits_role_ids)
    if role_id in parent_ids:
        raise HTTPException(400, "角色不能继承自身")
    if parent_ids:
        parents = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.id.in_(parent_ids),
                    IAMRole.tenant_id == principal.tenant_id,
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        if len(parents) != len(parent_ids):
            raise HTTPException(400, "继承角色不存在或不属于当前租户")
    now = datetime.now(timezone.utc)
    await db.execute(
        update(IAMRoleInherit)
        .where(
            IAMRoleInherit.tenant_id == principal.tenant_id,
            IAMRoleInherit.role_id == role_id,
            IAMRoleInherit.deleted_at.is_(None),
        )
        .values(deleted_at=now)
    )
    for parent_id in sorted(parent_ids):
        db.add(
            IAMRoleInherit(
                tenant_id=principal.tenant_id,
                role_id=role_id,
                inherits_role_id=parent_id,
                include_permissions=True,
                include_resources=False,
                created_by=principal.user_id,
                created_at=now,
            )
        )
    try:
        await db.flush()
    except Exception as exc:
        await db.rollback()
        raise HTTPException(400, "角色继承配置无效或形成循环") from exc
    await db.execute(
        update(IAMUserTenant)
        .where(
            IAMUserTenant.tenant_id == principal.tenant_id,
            IAMUserTenant.deleted_at.is_(None),
        )
        .values(
            perm_version=IAMUserTenant.perm_version + 1,
            updated_at=now,
        )
    )
    await write_audit(
        db,
        principal,
        "iam",
        "role_inherits_update",
        "iam_role",
        str(role_id),
        after={"inherits_role_ids": sorted(parent_ids)},
    )
    await db.commit()
    return {"ok": True, "inherits_role_ids": sorted(parent_ids)}


@router.get("/roles/{role_id}/effective-permissions")
async def role_effective_permissions(
    role_id: int,
    principal: Principal = Depends(require_permission("iam:role:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _find_role_for_tenant(db, role_id, principal.tenant_id)
    edges = list(
        (
            await db.execute(
                select(
                    IAMRoleInherit.role_id,
                    IAMRoleInherit.inherits_role_id,
                ).where(
                    IAMRoleInherit.tenant_id == principal.tenant_id,
                    IAMRoleInherit.include_permissions.is_(True),
                    IAMRoleInherit.deleted_at.is_(None),
                )
            )
        ).all()
    )
    effective = {role_id}
    while True:
        before = len(effective)
        for child, parent in edges:
            if int(child) in effective:
                effective.add(int(parent))
        if len(effective) == before:
            break
    rows = list(
        (
            await db.execute(
                select(
                    IAMRole.id.label("role_id"),
                    IAMRole.role_code,
                    IAMPermission.code,
                    IAMPermission.perm_name,
                    IAMRolePermission.effect,
                )
                .join(
                    IAMRolePermission,
                    IAMRolePermission.role_id == IAMRole.id,
                )
                .join(
                    IAMPermission,
                    IAMPermission.id == IAMRolePermission.permission_id,
                )
                .where(
                    IAMRolePermission.role_id.in_(effective),
                    IAMRolePermission.tenant_id == principal.tenant_id,
                    IAMRolePermission.deleted_at.is_(None),
                    IAMPermission.deleted_at.is_(None),
                )
                .order_by(IAMPermission.code.asc(), IAMRole.id.asc())
            )
        ).all()
    )
    allows = {str(row.code) for row in rows if row.effect != "deny"}
    denies = {str(row.code) for row in rows if row.effect == "deny"}
    direct = {
        str(row.code)
        for row in rows
        if int(row.role_id) == role_id and row.effect != "deny"
    }
    inherited = allows - direct
    return {
        "direct": sorted(direct),
        "inherited": sorted(inherited),
        "denied": sorted(denies),
        "effective": sorted(allows - denies),
        "sources": [
            {
                "role_id": int(row.role_id),
                "role_code": row.role_code,
                "permission": row.code,
                "permission_name": row.perm_name,
                "effect": row.effect,
            }
            for row in rows
        ],
    }


@router.get("/roles/{role_id}/resources")
async def role_resources(
    role_id: int,
    resource_type: str = Query("app", pattern="^(app|vm)$"),
    principal: Principal = Depends(require_permission("iam:role:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    role = await _find_role_for_tenant(db, role_id, principal.tenant_id)
    from app.iam.models import IAMResourceGrant

    model = App if resource_type == "app" else VirtualMachine
    filters = [
        IAMResourceGrant.tenant_id == principal.tenant_id,
        IAMResourceGrant.role_id == role.id,
        IAMResourceGrant.effect == "allow",
        IAMResourceGrant.deleted_at.is_(None),
    ]
    if resource_type == "app":
        filters.append(model.tenant_id == principal.tenant_id)
    rows = (
        await db.execute(
            select(model)
            .join(
                IAMResourceGrant,
                (IAMResourceGrant.resource_id == model.id)
                & (IAMResourceGrant.resource_type == resource_type),
            )
            .where(*filters)
            .order_by(model.sort_order.asc(), model.id.asc())
        )
    ).scalars().unique().all()
    return [
        {
            "id": int(row.id),
            "tenant_id": int(row.tenant_id),
            "name": row.name,
            "enabled": bool(row.enabled),
        }
        for row in rows
    ]


@router.get("/audit-logs")
async def audit_logs(
    response: Response,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    principal: Principal = Depends(require_permission("iam:audit:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(IAMAuditLog).where(IAMAuditLog.tenant_id == principal.tenant_id)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(IAMAuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    _set_no_store(response)
    await write_audit(
        db,
        principal,
        "iam",
        "audit_log_read",
        "iam_audit_log",
        None,
        after={"page": page, "page_size": page_size},
    )
    await db.commit()
    return {
        "items": [
            {
                "id": int(row.id),
                "created_at": row.created_at,
                "module": row.module,
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "result": row.result,
                "username": row.username,
                "http_status": row.http_status,
                "error_msg": row.error_msg,
                "before_data": row.before_data,
                "after_data": row.after_data,
                "extra": row.extra,
            }
            for row in rows
        ],
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (int(total or 0) + page_size - 1) // page_size),
    }


@router.post("/internal/authz/check")
async def internal_authz(
    req: InternalAuthzRequest,
    _: None = Depends(require_internal_token),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(IAMUser, req.user_id)
    membership = await get_membership(db, req.user_id, req.tenant_id)
    if user is None or user.status != "active" or membership is None:
        return {"allowed": False, "reason": "user_or_membership_invalid"}
    from app.iam.service import build_principal

    principal = await build_principal(db, user, membership, "")
    return {
        "allowed": principal.has_permission(req.permission),
        "permissions": sorted(principal.permissions),
        "perm_version": principal.perm_version,
    }


@router.get("/internal/users/{user_id}")
async def internal_user(
    user_id: int,
    _: None = Depends(require_internal_token),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await db.get(IAMUser, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(404, "用户不存在")
    return _user_view(user)

