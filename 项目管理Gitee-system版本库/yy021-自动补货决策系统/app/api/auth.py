"""门户 JWT 单点登录端点。"""

from __future__ import annotations

import hmac
import logging
import posixpath
import secrets
import time
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.security import (
    access_token_from_request,
    get_current_user,
    resolve_portal_user,
    sso_configured,
    verify_token,
)
from app.services.config_service import get_startup_animation_config
from app.services.permission_service import resolve_portal_account

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def safe_internal_path(raw: str | None) -> str:
    """只允许回跳到本应用内的绝对路径。"""
    candidate = unquote((raw or "/").strip())
    if (
        not candidate.startswith("/")
        or candidate.startswith("//")
        or "\\" in candidate
        or any(ord(ch) < 32 for ch in candidate)
    ):
        return "/"
    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return "/"
    normalized = posixpath.normpath(parsed.path)
    if not normalized.startswith("/") or normalized.startswith("//"):
        return "/"
    return f"{normalized}?{parsed.query}" if parsed.query else normalized


def _ensure_configured() -> None:
    if not sso_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="门户单点登录尚未配置",
        )


def _login_redirect(path: str, state: str) -> str:
    parsed = urlsplit(path)
    query = [(key, value) for key, value in parse_qsl(parsed.query) if key != "sso_checked"]
    query.append(("sso_checked", "1"))
    checked_path = urlunsplit(("", "", parsed.path, urlencode(query), ""))
    callback = (
        f"{settings.SSO_CALLBACK_URL}?"
        f"{urlencode({'path': checked_path, 'state': state})}"
    )
    return f"{settings.SSO_LOGIN_URL}?{urlencode({'redirect': callback})}"


def _portal_home_url() -> str:
    parsed = urlsplit(
        (settings.PORTAL_PUBLIC_BASE_URL or "").strip()
        or settings.SSO_LOGIN_URL
    )
    if not parsed.scheme or not parsed.netloc:
        return ""
    return urlunsplit((parsed.scheme, parsed.netloc, "/", "", ""))


def _delete_local_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        settings.SSO_TOKEN_COOKIE_NAME,
        path="/",
        secure=settings.SSO_COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        settings.AUTH_CSRF_COOKIE_NAME,
        path="/",
        secure=settings.SSO_COOKIE_SECURE,
        samesite="lax",
    )
    if settings.SSO_TOKEN_COOKIE_NAME != "jwt_token":
        response.delete_cookie(
            "jwt_token",
            path="/",
            secure=settings.SSO_COOKIE_SECURE,
            httponly=True,
            samesite="lax",
        )


@router.get("/sso-redirect")
async def sso_redirect(path: str = "/"):
    _ensure_configured()
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(
        _login_redirect(safe_internal_path(path), state),
        status_code=status.HTTP_302_FOUND,
    )
    response.set_cookie(
        key=settings.SSO_STATE_COOKIE_NAME,
        value=state,
        max_age=settings.SSO_STATE_TTL_SECONDS,
        httponly=True,
        secure=settings.SSO_COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/sso/callback")
async def sso_callback(
    request: Request,
    code: str = "",
    path: str = "/",
    state: str = "",
):
    _ensure_configured()
    target = safe_internal_path(path)
    expected_state = str(request.cookies.get(settings.SSO_STATE_COOKIE_NAME) or "")
    if not expected_state or not hmac.compare_digest(expected_state, state):
        logger.warning("门户 SSO 回调 state 校验失败")
        response = RedirectResponse(
            f"/api/auth/sso-redirect?{urlencode({'path': target})}",
            status_code=status.HTTP_302_FOUND,
        )
        response.delete_cookie(settings.SSO_STATE_COOKIE_NAME, path="/api/auth")
        response.headers["Cache-Control"] = "no-store"
        return response
    if not code:
        response = RedirectResponse(
            f"/api/auth/sso-redirect?{urlencode({'path': target})}",
            status_code=status.HTTP_302_FOUND,
        )
        response.delete_cookie(settings.SSO_STATE_COOKIE_NAME, path="/api/auth")
        response.headers["Cache-Control"] = "no-store"
        return response

    try:
        async with httpx.AsyncClient(timeout=settings.SSO_HTTP_TIMEOUT_SECONDS) as client:
            response = await client.post(
                f"{settings.PORTAL_API_BASE_URL.rstrip('/')}/api/auth/sso-exchange",
                json={"code": code},
                headers={"Accept": "application/json"},
            )
        response.raise_for_status()
        token = str(response.json()["access_token"])
        payload = verify_token(token)
    except (httpx.HTTPError, KeyError, TypeError, ValueError, HTTPException) as exc:
        # 回调失败不能再次跳回门户，否则会形成无限刷新循环。
        logger.warning(
            "门户 SSO 回调失败 type=%s detail=%s",
            type(exc).__name__,
            getattr(exc, "detail", str(exc)),
        )
        response = HTMLResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=(
                "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>门户登录失败</title>"
                "<body style='font-family:system-ui;background:#0f1419;color:#fff;"
                "display:grid;place-items:center;min-height:100vh;margin:0'>"
                "<main style='max-width:520px;padding:32px;text-align:center'>"
                "<h1>门户登录失败</h1>"
                "<p>账号授权或令牌校验未通过，请重新进入门户登录。</p>"
                f"<p><a style='color:#60a5fa' href='/api/auth/sso-redirect?"
                f"{urlencode({'path': target})}'>重新登录</a></p>"
                "</main></body></html>"
            ),
        )
        response.delete_cookie(settings.SSO_STATE_COOKIE_NAME, path="/api/auth")
        response.headers["Cache-Control"] = "no-store"
        return response

    max_age = max(0, int(payload["exp"]) - int(time.time()))
    try:
        from app.services.audit_service import record_login_event

        record_login_event(request, payload, event_type="login")
    except Exception:
        pass
    result = RedirectResponse(target, status_code=status.HTTP_302_FOUND)
    result.set_cookie(
        key=settings.SSO_TOKEN_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=settings.SSO_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    result.set_cookie(
        key=settings.AUTH_CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(32),
        max_age=max_age,
        httponly=False,
        secure=settings.SSO_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    result.delete_cookie(settings.SSO_STATE_COOKIE_NAME, path="/api/auth")
    result.headers["Cache-Control"] = "no-store"
    return result


@router.get("/me")
async def me(
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    current_user, app_access = await resolve_portal_user(
        user,
        access_token_from_request(request),
        force=True,
    )
    account = await resolve_portal_account(session, current_user, force_refresh=True)
    startup_animation = await get_startup_animation_config(session)
    return {
        "id": current_user["user_id"],
        "portal_uid": current_user.get("portal_uid"),
        "tenant_id": current_user.get("tenant_id"),
        "legacy_user_id": current_user.get("legacy_user_id"),
        "username": current_user["sub"],
        "display_name": current_user.get("display_name"),
        "avatar_url": current_user.get("avatar_url"),
        "roles": current_user.get("roles", []),
        "app_access": app_access,
        "account_id": account["id"],
        "system_level": account["system_level"],
        "system_level_label": account["system_level_label"],
        "portal_is_admin": account["portal_is_admin"],
        "permissions": account["permissions"],
        "permission_source": account.get("permission_source", "local"),
        "portal_permission_codes": account.get("portal_permission_codes", []),
        "first_seen_at": account["first_seen_at"],
        "last_login_at": account["last_login_at"],
        "portal_home_url": _portal_home_url(),
        "portal_logout_url": settings.PORTAL_LOGOUT_URL,
        "startup_animation": startup_animation,
    }


@router.post("/logout")
async def logout(request: Request, response: Response):
    try:
        token = access_token_from_request(request)
        if token:
            from app.services.audit_service import record_login_event

            record_login_event(request, verify_token(token), event_type="logout")
    except Exception:
        pass
    _delete_local_auth_cookies(response)
    return {"ok": True}


@router.get("/logout/portal")
async def logout_portal():
    response = RedirectResponse(
        settings.PORTAL_LOGOUT_URL,
        status_code=status.HTTP_302_FOUND,
    )
    _delete_local_auth_cookies(response)
    response.headers["Cache-Control"] = "no-store"
    return response
