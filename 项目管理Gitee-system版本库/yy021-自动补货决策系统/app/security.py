"""门户 JWT 鉴权与角色校验。"""

from __future__ import annotations

import asyncio
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.services.portal_assets import normalize_portal_avatar_url


def sso_configured() -> bool:
    return bool(
        (settings.PORTAL_JWKS_URL or "").strip()
        or (settings.JWT_SECRET or "").strip()
    )


def allowed_app_roles() -> set[str]:
    return {
        role.strip()
        for role in (settings.SSO_ALLOWED_ROLES or "").split(",")
        if role.strip()
    }


def has_app_access(user: dict[str, Any]) -> bool:
    return bool(allowed_app_roles() & set(user.get("roles", [])))


def access_token_from_request(request: Request) -> str:
    authorization = (request.headers.get("Authorization") or "").strip()
    if authorization.startswith("Bearer "):
        return authorization[7:].strip()
    return str(request.cookies.get(settings.SSO_TOKEN_COOKIE_NAME) or "").strip()


_portal_jwk_clients: dict[str, jwt.PyJWKClient] = {}


def _portal_jwk_client() -> jwt.PyJWKClient:
    url = (settings.PORTAL_JWKS_URL or "").strip()
    if not url:
        raise jwt.InvalidTokenError("PORTAL_JWKS_URL is not configured")
    client = _portal_jwk_clients.get(url)
    if client is None:
        client = jwt.PyJWKClient(
            url,
            cache_keys=True,
            lifespan=max(0, int(settings.PORTAL_JWKS_CACHE_SECONDS)),
            timeout=max(1, int(settings.SSO_HTTP_TIMEOUT_SECONDS)),
        )
        _portal_jwk_clients[url] = client
    return client


def verify_token(token: str) -> dict[str, Any]:
    if not sso_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="门户单点登录尚未配置",
        )

    secret = (settings.JWT_SECRET or "").strip()
    try:
        header = jwt.get_unverified_header(token)
        algorithm = str(header.get("alg") or "")
        if algorithm == "RS256":
            signing_key = _portal_jwk_client().get_signing_key_from_jwt(token)
            issuer = (settings.PORTAL_JWT_ISSUER or "").strip() or None
            audience = (settings.PORTAL_JWT_AUDIENCE or "").strip() or None
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=issuer,
                audience=audience,
                options={
                    "require": [
                        "exp", "iat", "iss", "aud", "sub",
                        "uid", "tid", "sid", "pv", "jti",
                    ],
                    "verify_iss": bool(issuer),
                    "verify_aud": bool(audience),
                },
                leeway=30,
            )
        elif algorithm == "HS256" and secret:
            payload = jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                options={"require": ["exp", "sub"], "verify_aud": False},
            )
            server_identity = (
                payload.get("token_type") == "service"
                and payload.get("user_id") == 0
            )
            if not bool(getattr(settings, "AUTH_LEGACY_HS256_ENABLED", False)) and not server_identity:
                raise jwt.InvalidTokenError("HS256 is only allowed for internal service tokens")
            if server_identity and not bool(getattr(settings, "AUTH_LEGACY_HS256_ENABLED", False)):
                if (
                    payload.get("iss") != settings.INTERNAL_JWT_ISSUER
                    or payload.get("aud") != settings.INTERNAL_JWT_AUDIENCE
                    or not isinstance(payload.get("scopes"), list)
                ):
                    raise jwt.InvalidTokenError("invalid internal service token claims")
        else:
            raise jwt.InvalidTokenError("unsupported JWT algorithm")
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已过期，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except (jwt.InvalidTokenError, jwt.PyJWKClientError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证无效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not isinstance(payload.get("sub"), str) or not payload["sub"].strip():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录凭证缺少用户名")
    raw_uid = payload.get("uid")
    raw_legacy_user_id = payload.get("legacy_uid", payload.get("user_id"))
    if raw_legacy_user_id is None:
        raw_legacy_user_id = raw_uid
    try:
        user_id = int(raw_legacy_user_id)
    except (TypeError, ValueError):
        user_id = None
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录凭证缺少用户 ID")
    payload["user_id"] = user_id
    payload["legacy_user_id"] = user_id
    if raw_uid is not None:
        try:
            payload["portal_uid"] = int(raw_uid)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录凭证缺少 UID") from exc
    raw_tenant_id = payload.get("tid")
    if raw_tenant_id is not None:
        try:
            payload["tenant_id"] = int(raw_tenant_id)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录凭证缺少租户 ID") from exc
    roles = payload.get("roles")
    if roles is None:
        payload["roles"] = []
    elif not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录凭证角色格式无效")
    return payload


def get_current_user(request: Request) -> dict[str, Any]:
    token = access_token_from_request(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或登录已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_token(token)


def current_login_name(request: Request) -> str:
    """返回认证中间件解析出的登录账号；无认证上下文时使用 system。"""
    identity = getattr(request.state, "user", None) or {}
    for key in ("sub", "username"):
        value = str(identity.get(key) or "").strip()
        if value:
            return value
    return "system"


_portal_user_cache: dict[tuple[int, int], tuple[float, dict[str, Any], bool]] = {}


def _is_service_identity(user: dict[str, Any]) -> bool:
    return user.get("token_type") == "service" and user.get("user_id") == 0


async def resolve_portal_user(
    user: dict[str, Any],
    token: str,
    *,
    force: bool = False,
) -> tuple[dict[str, Any], bool]:
    """返回门户数据库中的当前用户及门户应用可见性。

    JWT 只用于证明身份；账号启用状态、角色和门户应用可见范围以门户实时数据为准。
    """
    if _is_service_identity(user):
        return user, True

    live_check = bool(getattr(settings, "SSO_PORTAL_USER_CHECK_ENABLED", True))
    if not live_check:
        return user, has_app_access(user)

    user_id = int(user["user_id"])
    portal_uid = int(user.get("portal_uid") or user_id)
    tenant_id = int(user.get("tenant_id") or 1)
    cache_key = (tenant_id, portal_uid)
    cache_seconds = max(0, int(settings.SSO_PORTAL_USER_CACHE_SECONDS))
    now = time.monotonic()
    cached = _portal_user_cache.get(cache_key)
    if not force and cache_seconds and cached and cached[0] > now:
        return cached[1], cached[2]

    base_url = settings.PORTAL_API_BASE_URL.rstrip("/")
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=settings.SSO_HTTP_TIMEOUT_SECONDS) as client:
            me_response, apps_response, permissions_response = await asyncio.gather(
                client.get(f"{base_url}/api/v1/iam/auth/me", headers=headers),
                client.get(f"{base_url}/api/apps", headers=headers),
                client.get(settings.PORTAL_IAM_PERMISSIONS_URL, headers=headers),
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="无法连接企业门户校验账号权限",
        ) from exc

    if (
        me_response.status_code == 401
        or apps_response.status_code == 401
        or permissions_response.status_code == 401
    ):
        _portal_user_cache.pop(cache_key, None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="门户账号已失效或已退出，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if (
        me_response.status_code != 200
        or apps_response.status_code != 200
        or permissions_response.status_code != 200
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="企业门户权限校验暂不可用",
        )

    try:
        current = me_response.json()
        visible_apps = apps_response.json()
        permission_data = permissions_response.json()
        portal_permissions = permission_data.get("items")
        if not isinstance(portal_permissions, list):
            raise ValueError("invalid portal permissions")
        if str(current.get("status") or "").lower() not in ("active", "enabled"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="门户账号已停用，请联系管理员",
            )
        raw_roles = current.get("roles")
        if not isinstance(raw_roles, list):
            raise ValueError("invalid roles")
        roles = [
            role.get("role_code")
            if isinstance(role, dict)
            else role
            for role in raw_roles
        ]
        if not all(isinstance(role, str) and role for role in roles):
            raise ValueError("invalid role code")
        legacy_user_id = current.get("legacy_user_id", current.get("id"))
        portal_uid = current.get("uid")
        tenant_id = current.get("tenant_id")
        resolved = {
            **user,
            "sub": str(current["username"]),
            "user_id": int(legacy_user_id),
            "legacy_user_id": int(legacy_user_id),
            "portal_uid": int(portal_uid),
            "tenant_id": int(tenant_id),
            "roles": roles,
            "display_name": current.get("display_name"),
            "avatar_url": normalize_portal_avatar_url(current.get("avatar_url")),
            "portal_permissions": [
                item for item in portal_permissions
                if isinstance(item, str)
            ],
            "portal_is_platform_admin": bool(permission_data.get("is_platform_admin")),
        }
        app_access = any(
            int(app.get("id", -1)) == int(settings.PORTAL_APP_ID)
            for app in visible_apps
            if isinstance(app, dict)
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="企业门户返回的账号权限数据无效",
        ) from exc

    if cache_seconds:
        _portal_user_cache[cache_key] = (
            now + cache_seconds,
            resolved,
            app_access,
        )
    return resolved, app_access


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if "admin" not in user.get("roles", []):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员权限")
    return user


def require_admin_or_gm(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    roles = user.get("roles", [])
    if "admin" not in roles and "gm" not in roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员或 GM 权限")
    return user


def make_service_token(
    subject: str = "report-bot",
    *,
    expires_minutes: int = 60,
    scopes: tuple[str, ...] = ("report:read",),
) -> str:
    """签发仅用于系统内部任务的服务身份令牌。"""
    secret = (settings.JWT_SECRET or "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET 未配置，无法签发服务身份令牌")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "user_id": 0,
        "roles": [],
        "token_type": "service",
        "iss": settings.INTERNAL_JWT_ISSUER,
        "aud": settings.INTERNAL_JWT_AUDIENCE,
        "scopes": list(scopes),
        "jti": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + timedelta(minutes=max(1, expires_minutes)),
    }
    # 内部服务身份令牌不等同于门户用户令牌，固定使用对称 HS256。
    return jwt.encode(payload, secret, algorithm="HS256")
