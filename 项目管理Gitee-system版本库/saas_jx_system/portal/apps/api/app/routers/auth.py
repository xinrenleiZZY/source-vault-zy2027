"""Legacy `/api/auth/*` compatibility routes backed by phase-1 IAM."""
from __future__ import annotations

import uuid
import logging
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, set_tenant_context
from app.health import readiness_response
from app.iam.cookies import clear_auth_cookies, set_auth_cookies
from app.iam.crypto import create_access_token
from app.iam.dependencies import get_principal
from app.iam.legacy import load_legacy_user, sync_user_and_roles
from app.iam.models import IAMRole, IAMUser, IAMUserRole, IAMUserTenant
from app.iam.models import IAMTenant
from app.iam.service import (
    IAMError,
    Principal,
    RequestMeta,
    build_principal,
    get_membership,
    hash_password,
    login as iam_login,
    logout as iam_logout,
    permission_matches,
    revoke_all_user_sessions,
    validate_new_password,
    verify_password,
    write_audit,
)
from app.iam.settings import get_settings
from app.models.user import User
from app.models.app import App
from app.schemas.app import LoginResponse, LoginUserInfo
from app.schemas.user import (
    ChangePasswordRequest,
    ForgotPasswordLookupRequest,
    ForgotPasswordResetRequest,
    ForgotPasswordSendRequest,
    LoginRequest,
    MeResponse,
    RegisterRequest,
)
from app.security import (
    consume_sso_code,
    create_sso_code,
    get_current_user,
    get_password_hash,
    resolve_avatar_url,
)
from app.services.access import client_ip_from_headers
from app.services.resource_grants import can_access_resource
from app.services.resource_sharing import active_shared_resource_ids
from app.services.password_reset import (
    CODE_TTL_SECONDS,
    RESEND_COOLDOWN_SECONDS,
    ResetCodeError,
    discard_reset_code,
    issue_reset_code,
    load_reset_account,
    send_email_code,
    send_feishu_code,
    smtp_ready,
    verify_reset_code,
)
from app.services.object_storage import (
    ObjectStorageError,
    branding_logo_url,
    get_object_storage_settings,
    upload_object,
)
from app.services.branding import get_brand_profile_async
from app.services.notifications import (
    acknowledge_password_warning,
    create_onboarding_guide,
    create_password_security_notification,
)
from app.services.employee_refresh import refresh_employee_after_login
from app.iam.security_center import (
    get_security_policy,
    password_expiration,
    upsert_security_case,
    validate_password_for_policy,
)
from app.validation import normalize_username, username_error

router = APIRouter(tags=["auth"])
logger = logging.getLogger("portal-api.auth")


@router.get("/branding/logo", include_in_schema=False)
async def public_branding_logo() -> RedirectResponse:
    """Redirect to replaceable OSS branding with a local frontend fallback."""
    logo_url = await branding_logo_url()
    if not logo_url:
        brand = await get_brand_profile_async()
        return RedirectResponse(
            brand.assets.logo_fallback,
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Cache-Control": "no-store"},
        )
    return RedirectResponse(
        logo_url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        headers={"Cache-Control": "public, max-age=30"},
    )


@router.get("/branding/profile", include_in_schema=False)
async def public_brand_profile(response: Response) -> dict:
    """Return the runtime brand profile used by the portal frontend."""
    response.headers["Cache-Control"] = "public, max-age=30"
    return (await get_brand_profile_async()).public_dict()


def _request_meta(request: Request) -> RequestMeta:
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


def _redirect_syntax_allowed(raw: str | None) -> bool:
    if not raw:
        return True
    value = raw.strip()
    if value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return True
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _normalized_origin(raw: str) -> str | None:
    parsed = urlparse(raw.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.username or parsed.password:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}".rstrip("/")


async def _registered_sso_app(
    raw: str | None,
    db: AsyncSession,
    tenant_id: int,
) -> App:
    if not raw or raw.strip().startswith("/"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "签发 SSO 授权码必须提供已注册应用的绝对回调地址",
        )
    value = raw.strip()
    if not _redirect_syntax_allowed(value):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "回调地址格式无效")
    settings = get_settings()
    if not settings.allow_registered_app_origins:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "门户未启用已注册应用 SSO 回调",
        )
    target_origin = _normalized_origin(value)
    if target_origin is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "回调地址格式无效")

    await set_tenant_context(db, tenant_id)
    shared_ids = await active_shared_resource_ids(
        db,
        tenant_id=tenant_id,
        resource_type="app",
    )
    apps = (
        await db.execute(
            select(App).where(
                (App.tenant_id == tenant_id)
                | (App.id.in_(shared_ids) if shared_ids else False)
            )
        )
    ).scalars().unique().all()
    matched: list[App] = []
    for app in apps:
        app_origin = _normalized_origin(app.url or "")
        if app_origin is None:
            continue
        if app_origin == target_origin:
            matched.append(app)
    if not matched:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "回调地址未绑定已注册应用",
        )
    if len(matched) > 1:
        logger.warning(
            "ambiguous SSO redirect origin: tenant=%s origin=%s apps=%s",
            tenant_id,
            target_origin,
            [int(app.id) for app in matched],
        )
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "回调地址匹配到多个应用，请联系管理员",
        )
    app = matched[0]
    if not app.enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "目标应用已停用")
    return app


def _user_info(payload: dict) -> LoginUserInfo:
    return LoginUserInfo(
        id=int(payload["id"]),
        username=str(payload["username"]),
        display_name=payload.get("display_name"),
        avatar_url=resolve_avatar_url(payload.get("avatar_url")),
        roles=list(payload.get("roles") or []),
    )


async def _legacy_for_iam(
    db: AsyncSession,
    iam_user_id: int,
    tenant_id: int | None = None,
) -> User:
    iam_user = await db.get(IAMUser, iam_user_id)
    if iam_user is None:
        raise HTTPException(500, "IAM 账号不存在")
    return await sync_user_and_roles(db, iam_user, tenant_id)


async def _sso_legacy_user(
    db: AsyncSession,
    iam_user_id: int,
    tenant_id: int,
) -> User:
    """Build the same IAM authorization context used by authenticated APIs."""
    await set_tenant_context(db, tenant_id)
    iam_user = await db.get(IAMUser, iam_user_id)
    if (
        iam_user is None
        or iam_user.status != "active"
        or iam_user.deleted_at is not None
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "账号已停用或不存在",
        )
    membership = await get_membership(db, iam_user_id, tenant_id)
    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "当前账号没有有效租户",
        )
    try:
        principal = await build_principal(
            db,
            iam_user,
            membership,
            "",
        )
    except IAMError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    try:
        return await load_legacy_user(db, principal)
    except ValueError as exc:
        logger.error(
            "IAM legacy user mapping missing during SSO authorization: user_id=%s tenant_id=%s",
            iam_user_id,
            tenant_id,
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "账号映射异常，请联系管理员",
        ) from exc


async def _can_sso_to_app(
    db: AsyncSession,
    user: User,
    app: App,
) -> bool:
    permissions = getattr(user, "iam_permissions", ()) or ()
    if not any(
        permission_matches(str(permission), "portal:app:read")
        for permission in permissions
    ):
        return False
    return await can_access_resource(db, user, app)


async def _persist_password_security_notifications(
    db: AsyncSession,
    *,
    iam_user_id: int,
    username: str,
    tenant_ids: list[int],
    must_change_password: bool,
    password_is_weak: bool,
) -> None:
    """Create login security notices in every tenant the account can enter."""
    for tenant_id in dict.fromkeys(tenant_ids):
        try:
            await set_tenant_context(db, int(tenant_id))
            legacy_user = await _legacy_for_iam(db, iam_user_id, int(tenant_id))
            await create_password_security_notification(
                db,
                legacy_user,
                int(tenant_id),
                must_change_password=must_change_password,
                password_is_weak=password_is_weak,
            )
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.warning(
                "password security notification failed: username=%s tenant_id=%s error=%s",
                username,
                tenant_id,
                exc,
            )


@router.get("/health", tags=["system"])
async def health():
    return await readiness_response()


@router.get("/auth/check-username")
async def check_username(
    username: str = Query(..., min_length=1, max_length=80),
    db: AsyncSession = Depends(get_db),
) -> dict:
    normalized = normalize_username(username)
    if error := username_error(normalized):
        return {
            "username": normalized,
            "valid": False,
            "available": False,
            "message": error,
        }
    exists = (
        await db.execute(
            select(IAMUser.id).where(
                IAMUser.username == normalized,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    return {
        "username": normalized,
        "valid": True,
        "available": exists is None,
        "message": "用户名可用" if exists is None else "该用户名已被注册",
    }


@router.get("/auth/registration-tenants")
async def registration_tenants(
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not get_settings().allow_self_registration:
        return {"items": [], "self_registration_enabled": False}
    rows = (
        await db.execute(
            select(IAMTenant)
            .where(
                IAMTenant.status == "active",
                IAMTenant.deleted_at.is_(None),
            )
            .order_by(IAMTenant.id.asc())
        )
    ).scalars().all()
    return {
        "items": [
            {
                "tenant_id": int(row.id),
                "tenant_code": row.code,
                "tenant_name": row.name,
            }
            for row in rows
        ],
        "self_registration_enabled": True,
    }


@router.post("/auth/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Public registration is opt-in; enterprise deployments keep it disabled."""
    if not get_settings().allow_self_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "系统已关闭自助注册")
    username = normalize_username(req.username)
    if error := username_error(username):
        raise HTTPException(400, error)
    validate_new_password(req.password)
    if (
        await db.execute(
            select(IAMUser.id).where(
                IAMUser.username == username,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none():
        raise HTTPException(409, f"用户名 '{username}' 已被注册")
    tenant = None
    if req.tenant_code and req.tenant_code.strip():
        tenant = (
            await db.execute(
                select(IAMTenant).where(
                    IAMTenant.code == req.tenant_code.strip(),
                    IAMTenant.status == "active",
                    IAMTenant.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
    else:
        tenants = (
            await db.execute(
                select(IAMTenant)
                .where(
                    IAMTenant.status == "active",
                    IAMTenant.deleted_at.is_(None),
                )
                .order_by(IAMTenant.id.asc())
                .limit(2)
            )
        ).scalars().all()
        if len(tenants) == 1:
            tenant = tenants[0]
        elif len(tenants) > 1:
            raise HTTPException(
                400, "存在多个租户，注册时必须提供 tenant_code 或使用邀请链接"
            )
    if tenant is None:
        raise HTTPException(400, "目标租户不存在、已停用或未指定")
    tenant_id = int(tenant.id)
    policy = await get_security_policy(db, tenant_id)
    try:
        validate_password_for_policy(req.password, policy)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    user = IAMUser(
        tenant_id=0,
        username=username,
        display_name=req.display_name or username,
        user_type="person",
        status="active",
        password_hash=hash_password(req.password),
        password_alg="bcrypt",
        password_expires_at=password_expiration(policy),
    )
    db.add(user)
    await db.flush()
    db.add(
        IAMUserTenant(
            tenant_id=tenant_id,
            user_id=user.id,
            membership_type="guest",
            is_default=True,
            perm_version=1,
            status="active",
            source="invite",
        )
    )
    await db.flush()
    role = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == tenant_id,
                IAMRole.role_code == "guest",
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if role is None:
        raise HTTPException(500, "访客角色未初始化")
    db.add(
        IAMUserRole(
            tenant_id=tenant_id,
            user_id=user.id,
            role_id=role.id,
            grant_source="sync",
            status="active",
        )
    )
    await db.flush()
    await sync_user_and_roles(db, user, tenant_id)
    await db.commit()
    try:
        await set_tenant_context(db, tenant_id)
        await create_onboarding_guide(db, tenant_id, username)
        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.warning(
            "registration onboarding notification failed: username=%s error=%s",
            username,
            exc,
        )
    result = await iam_login(db, username, req.password, _request_meta(request))
    if result.get("refresh_token"):
        set_auth_cookies(response, str(result["refresh_token"]))
    return LoginResponse(
        access_token=str(result["access_token"]),
        expires_in=int(result["expires_in"]),
        user=_user_info(result["user"]),
        password_needs_update=bool(result.get("must_change_password")),
    )


@router.post("/auth/login", response_model=LoginResponse)
async def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    redirect: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    if not _redirect_syntax_allowed(redirect):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "回调地址不在允许列表")
    try:
        result = await iam_login(db, req.username, req.password, _request_meta(request))
    except IAMError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    selected_tenant_id = (
        int(result["tenant_id"]) if result.get("tenant_id") else None
    )
    if result.get("access_token") and selected_tenant_id:
        user_payload = result.get("user") or {}
        background_tasks.add_task(
            refresh_employee_after_login,
            tenant_id=selected_tenant_id,
            legacy_user_id=int(
                user_payload.get("legacy_user_id")
                or user_payload.get("id")
                or 0
            ),
            access_token=str(result["access_token"]),
        )
    external_redirect = bool(
        redirect and not redirect.strip().startswith("/")
    )

    if result.get("requires_tenant_selection"):
        await _persist_password_security_notifications(
            db,
            iam_user_id=int(result["user"].get("uid") or 0),
            username=req.username,
            tenant_ids=[
                int(item["tenant_id"])
                for item in (result.get("tenants") or [])
                if item.get("tenant_id")
            ],
            must_change_password=bool(result.get("must_change_password")),
            password_is_weak=len(req.password) < 8,
        )
        return LoginResponse(
            access_token="",
            expires_in=0,
            user=_user_info(result["user"]),
            password_needs_update=bool(result.get("must_change_password")),
            requires_tenant_selection=True,
            tenant_ticket=result.get("tenant_ticket"),
            tenants=list(result.get("tenants") or []),
        )

    access_token = str(result["access_token"])
    must_change_password = bool(result.get("must_change_password"))
    sso_user = None
    redirect_app: App | None = None
    if external_redirect and selected_tenant_id and not must_change_password:
        redirect_app = await _registered_sso_app(
            redirect,
            db,
            selected_tenant_id,
        )
        sso_user = await _sso_legacy_user(
            db,
            int(result["user"].get("uid") or 0),
            selected_tenant_id,
        )
        if not await _can_sso_to_app(db, sso_user, redirect_app):
            await write_audit(
                db,
                sso_user,
                "iam",
                "sso_app_access_denied",
                "app",
                str(redirect_app.id),
                after={
                    "app_code": redirect_app.app_code,
                    "app_name": redirect_app.name,
                },
                result="failure",
                error="用户无权访问目标应用",
            )
            await db.commit()
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "当前账号无权访问目标应用",
            )

    if result.get("refresh_token"):
        set_auth_cookies(response, str(result["refresh_token"]))
    if selected_tenant_id is not None:
        await _persist_password_security_notifications(
            db,
            iam_user_id=int(result["user"].get("uid") or 0),
            username=req.username,
            tenant_ids=[selected_tenant_id],
            must_change_password=must_change_password,
            password_is_weak=len(req.password) < 8,
        )
    sso_code = None
    if external_redirect and sso_user is not None and redirect_app is not None:
        await db.commit()
        sso_code = await create_sso_code(sso_user, access_token)
    return LoginResponse(
        access_token=access_token,
        expires_in=int(result["expires_in"]),
        user=_user_info(result["user"]),
        sso_code=sso_code,
        password_needs_update=must_change_password,
    )


@router.post("/auth/forgot-password/channels")
async def forgot_password_channels(
    req: ForgotPasswordLookupRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    account = await load_reset_account(db, req.username)
    channels = account.channels() if account else []
    return {
        "username": req.username,
        "can_reset": bool(channels),
        "channels": channels,
        "message": (
            ""
            if channels
            else "该账号未绑定邮箱或飞书，无法自助找回密码，请联系管理员重置"
        ),
    }


@router.post("/auth/forgot-password/send-code")
async def forgot_password_send_code(
    req: ForgotPasswordSendRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    account = await load_reset_account(db, req.username)
    if account is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "账号不存在，或未绑定邮箱/飞书，请联系管理员重置密码",
        )
    available = {item["type"]: item for item in account.channels()}
    target = available.get(req.channel)
    if target is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "该账号未绑定所选找回渠道，请联系管理员重置密码",
        )
    if req.channel == "email" and not smtp_ready():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "邮件验证码服务暂未配置，请联系管理员重置密码",
        )

    try:
        code = await issue_reset_code(req.username, req.channel)
    except ResetCodeError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    try:
        if req.channel == "email":
            assert account.email is not None
            await send_email_code(account.email, code)
        else:
            assert account.feishu_open_id is not None
            await send_feishu_code(
                account.feishu_open_id,
                req.username,
                code,
            )
    except Exception as exc:
        await discard_reset_code(req.username, req.channel)
        logger.warning(
            "password reset code delivery failed: channel=%s username=%s error=%s",
            req.channel,
            req.username,
            exc,
        )
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "验证码发送失败，请稍后重试或联系管理员重置密码",
        ) from exc

    return {
        "ok": True,
        "channel": req.channel,
        "target": target["target"],
        "expires_in": CODE_TTL_SECONDS,
        "resend_after": RESEND_COOLDOWN_SECONDS,
    }


@router.post("/auth/forgot-password/reset")
async def forgot_password_reset(
    req: ForgotPasswordResetRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    account = await load_reset_account(db, req.username)
    if account is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "账号不存在，或未绑定邮箱/飞书，请联系管理员重置密码",
        )
    available = {item["type"] for item in account.channels()}
    if req.channel not in available:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "该账号未绑定所选找回渠道，请联系管理员重置密码",
        )
    if verify_password(req.new_password, account.user.password_hash):
        raise HTTPException(400, "新密码不能与当前密码相同")

    try:
        await verify_reset_code(req.username, req.channel, req.code)
    except ResetCodeError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    account.user.password_hash = hash_password(req.new_password)
    account.user.password_changed_at = datetime.now(timezone.utc)
    account.user.must_change_password = False
    tenant_ids = (
        await db.execute(
            select(IAMUserTenant.tenant_id).where(
                IAMUserTenant.user_id == account.user.id,
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    if tenant_ids:
        reset_policy = await get_security_policy(db, int(tenant_ids[0]))
        try:
            validate_password_for_policy(req.new_password, reset_policy)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        account.user.password_expires_at = password_expiration(reset_policy)
    for tenant_id in tenant_ids:
        await set_tenant_context(db, int(tenant_id))
        await acknowledge_password_warning(
            db, account.user.username, int(tenant_id)
        )
    await revoke_all_user_sessions(
        db, int(account.user.id), "forgot_password_reset"
    )
    await sync_user_and_roles(db, account.user)
    await write_audit(
        db,
        None,
        "iam",
        "password_reset",
        "iam_user",
        str(account.user.id),
        after={"channel": req.channel},
    )
    await db.commit()
    clear_auth_cookies(response)
    return {"ok": True, "re_login_required": True}


@router.post("/auth/select-tenant")
async def select_tenant(
    ticket: str,
    tenant_id: int,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.iam.service import select_tenant as do_select

    try:
        result = await do_select(db, ticket, tenant_id, _request_meta(request))
    except IAMError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    set_auth_cookies(response, str(result["refresh_token"]))
    user_payload = result.get("user") or {}
    background_tasks.add_task(
        refresh_employee_after_login,
        tenant_id=int(result.get("tenant_id") or tenant_id),
        legacy_user_id=int(
            user_payload.get("legacy_user_id")
            or user_payload.get("id")
            or 0
        ),
        access_token=str(result["access_token"]),
    )
    return {k: v for k, v in result.items() if k != "refresh_token"}


class SSOExchangeRequest(BaseModel):
    code: str


class SSOAuthorizeResponse(BaseModel):
    sso_code: str


class SSOAuthorizeRequest(BaseModel):
    redirect: str | None = None


class SSOExchangeResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    roles: list[str] = []


@router.post("/auth/sso-authorize", response_model=SSOAuthorizeResponse)
async def sso_authorize(
    request: Request,
    req: SSOAuthorizeRequest | None = None,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> SSOAuthorizeResponse:
    if principal.must_change_password:
        await upsert_security_case(
            db,
            tenant_id=int(principal.tenant_id),
            case_type="initial_password_bypass",
            target_type="user",
            target_id=principal.username,
            target_label=principal.display_name or principal.username,
            reason="初始密码未修改时请求签发第三方 SSO 授权码",
            severity="warning",
            metadata={"redirect": req.redirect if req else None},
        )
        await db.commit()
        raise HTTPException(
            status.HTTP_428_PRECONDITION_REQUIRED,
            "必须先修改初始密码",
        )
    redirect = (req.redirect or "").strip() if req else ""
    if not redirect or redirect.startswith("/"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "签发 SSO 授权码必须提供已注册应用的绝对回调地址",
        )
    redirect_app = await _registered_sso_app(
        redirect,
        db,
        principal.tenant_id,
    )
    try:
        legacy = await load_legacy_user(db, principal)
    except ValueError as exc:
        logger.error(
            "IAM legacy user mapping missing during SSO authorization: user_id=%s tenant_id=%s",
            principal.user_id,
            principal.tenant_id,
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "账号映射异常，请联系管理员",
        ) from exc
    if not await _can_sso_to_app(db, legacy, redirect_app):
        await write_audit(
            db,
            principal,
            "iam",
            "sso_app_access_denied",
            "app",
            str(redirect_app.id),
            after={
                "app_code": redirect_app.app_code,
                "app_name": redirect_app.name,
            },
            result="failure",
            error="用户无权访问目标应用",
        )
        await db.commit()
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "当前账号无权访问目标应用",
        )
    token, _ = create_access_token(principal)
    return SSOAuthorizeResponse(sso_code=await create_sso_code(legacy, token))


@router.post("/auth/sso-exchange", response_model=SSOExchangeResponse)
async def sso_exchange(req: SSOExchangeRequest) -> SSOExchangeResponse:
    data = await consume_sso_code(req.code)
    if data is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "授权码无效或已过期")
    return SSOExchangeResponse(
        access_token=data["access_token"],
        user_id=data["user_id"],
        username=data["username"],
        display_name=data["display_name"],
        avatar_url=data["avatar_url"],
        roles=data["roles"],
    )


@router.post("/auth/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        await iam_logout(db, request.cookies.get("portal_refresh"))
    finally:
        clear_auth_cookies(response)
    return {"ok": True}


@router.get("/auth/me", response_model=MeResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> MeResponse:
    permissions = sorted(getattr(current_user, "iam_permissions", set()) or set())
    roles = list(getattr(current_user, "iam_current_roles", ()) or ())
    return MeResponse(
        id=current_user.id,
        username=current_user.username,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=resolve_avatar_url(current_user.avatar_url),
        roles=roles,
        permissions=permissions,
        tenant_id=getattr(current_user, "iam_tenant_id", None),
        tenant_code=getattr(current_user, "iam_tenant_code", None),
        membership_type=getattr(current_user, "iam_membership_type", None),
    )


@router.post("/auth/change-password", status_code=status.HTTP_200_OK)
async def change_password(
    req: ChangePasswordRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    iam_user = await db.get(IAMUser, getattr(current_user, "iam_user_id", None))
    if iam_user is None or not verify_password(req.old_password, iam_user.password_hash):
        raise HTTPException(400, "原密码错误")
    if req.old_password == req.new_password:
        raise HTTPException(400, "新密码不能与原密码相同")
    policy = await get_security_policy(db, int(current_user.iam_tenant_id))
    try:
        validate_password_for_policy(req.new_password, policy)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    iam_user.password_hash = hash_password(req.new_password)
    iam_user.password_changed_at = datetime.now(timezone.utc)
    iam_user.password_expires_at = password_expiration(policy)
    iam_user.must_change_password = False
    await acknowledge_password_warning(
        db, current_user.username, int(current_user.iam_tenant_id)
    )
    await revoke_all_user_sessions(db, int(iam_user.id), "password_changed")
    await sync_user_and_roles(db, iam_user)
    await write_audit(
        db,
        Principal(
            user_id=int(iam_user.id),
            legacy_user_id=int(iam_user.legacy_user_id or 0),
            username=iam_user.username,
            display_name=iam_user.display_name,
            email=iam_user.email,
            avatar_url=iam_user.avatar_url,
            tenant_id=int(current_user.iam_tenant_id),
            tenant_code="",
            session_id=str(current_user.iam_session_id),
            perm_version=0,
        ),
        "iam",
        "password_change",
        "iam_user",
        str(iam_user.id),
    )
    await db.commit()
    clear_auth_cookies(response)
    return {"ok": True, "re_login_required": True}


AVATAR_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_AVATAR_SIZE = 2 * 1024 * 1024


@router.post("/auth/avatar", status_code=status.HTTP_200_OK)
async def upload_avatar(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    ext = Path(file.filename or ".png").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"不支持的文件格式，仅允许：{', '.join(ALLOWED_EXTENSIONS)}")
    content = await file.read()
    if len(content) > MAX_AVATAR_SIZE:
        raise HTTPException(400, "头像文件不能超过 2MB")
    filename = f"{current_user.id}_{uuid.uuid4().hex[:8]}{ext}"
    settings = get_object_storage_settings()
    if settings.write_enabled:
        iam_user_id = int(getattr(current_user, "iam_user_id", current_user.id))
        key = f"{settings.avatar_prefix}/{iam_user_id}/{filename}"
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
                    "user_id": str(iam_user_id),
                },
            )
        except ObjectStorageError as exc:
            logger.error("avatar object storage upload failed: %s", exc)
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "头像存储服务暂时不可用，请稍后重试",
            ) from exc
        avatar_url = stored["url"]
    else:
        (AVATAR_DIR / filename).write_bytes(content)
        avatar_url = f"/static/avatars/{filename}"
    current_user.avatar_url = avatar_url
    iam_user = await db.get(IAMUser, getattr(current_user, "iam_user_id", None))
    if iam_user is not None:
        iam_user.avatar_url = avatar_url
        await sync_user_and_roles(db, iam_user)
    db.add(current_user)
    await db.commit()
    return {"avatar_url": resolve_avatar_url(avatar_url)}
