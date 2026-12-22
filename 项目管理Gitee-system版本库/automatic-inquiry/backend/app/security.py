"""JWT 验签与角色守卫。

门户一期令牌是 RS256，公钥通过 JWKS 发布；旧 HS256 仅作为调试/过渡兼容。
取 token 的顺序：Authorization: Bearer  →  HttpOnly cookie（jwt_token）。
"""

import asyncio
import hashlib
import time
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status

from . import audit_context, config


_JWK_CLIENT: jwt.PyJWKClient | None = None
_PROFILE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _jwk_client() -> jwt.PyJWKClient:
    global _JWK_CLIENT
    if _JWK_CLIENT is None:
        if not config.PORTAL_JWKS_URL:
            raise jwt.InvalidTokenError("portal JWKS URL is not configured")
        _JWK_CLIENT = jwt.PyJWKClient(
            config.PORTAL_JWKS_URL,
            cache_keys=True,
            lifespan=300,
        )
    return _JWK_CLIENT


def verify_token(token: str) -> dict[str, Any]:
    """验签 JWT，返回 payload；失败抛 401。"""
    try:
        header = jwt.get_unverified_header(token)
        algorithm = str(header.get("alg") or "")
        if algorithm == "RS256":
            signing_key = _jwk_client().get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=config.PORTAL_JWT_ISSUER,
                audience=config.PORTAL_JWT_AUDIENCE,
                options={"require": ["exp", "sub"]},
            )
        if algorithm == "HS256" and config.ALLOW_DEV_LOGIN and config.JWT_SECRET:
            return jwt.decode(
                token,
                config.JWT_SECRET,
                algorithms=["HS256"],
                options={"require": ["exp", "sub"]},
            )
        raise jwt.InvalidTokenError("unsupported JWT algorithm")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌无效")


def extract_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:].strip()
        if token:
            return token
    return request.cookies.get(config.SSO_TOKEN_COOKIE_NAME)


def _claim_codes(value: Any) -> list[str]:
    """把门户 JWT 中字符串或对象形式的角色/岗位统一成编码列表。"""
    if value in (None, ""):
        return []
    values = value if isinstance(value, (list, tuple, set)) else [value]
    result: list[str] = []
    for item in values:
        if isinstance(item, dict):
            code = next((
                item.get(key)
                for key in ("code", "role_code", "position_code", "value")
                if item.get(key)
            ), "")
        else:
            code = item
        code = str(code or "").strip().lower()
        if code:
            result.append(code)
    return result


def normalize_user(payload: dict[str, Any], request: Request | None = None) -> dict[str, Any]:
    roles = _claim_codes(
        payload.get("roles") or payload.get("role_codes") or payload.get("role")
    )
    positions = (
        payload.get("positions")
        or payload.get("position_codes")
        or payload.get("position")
        or []
    )
    positions = _claim_codes(positions)
    return {
        "id": payload.get("user_id") or payload.get("uid"),
        "username": payload.get("sub"),
        "display_name": payload.get("display_name") or payload.get("sub"),
        "avatar_url": normalize_portal_avatar_url(payload.get("avatar_url")),
        "roles": roles,
        "positions": positions,
        "tenant_id": payload.get("tenant_id") or payload.get("tid"),
        "primary_org_id": payload.get("primary_org_id") or payload.get("department_id"),
        "exp": payload.get("exp"),
    }


def normalize_portal_avatar_url(value: Any) -> str | None:
    """把门户返回的头像地址转成本系统可直接加载的绝对地址。

    门户数据库通常保存 ``/static/avatars/xxx.png``。如果外部应用直接把它放进
    ``<img src>``，浏览器会请求外部应用自己的静态目录而不是门户，因此这里按
    ``PORTAL_API_BASE_URL`` 补全。只接受 http(s)，避免把异常协议带进页面。
    """
    raw = str(value or "").strip()
    if not raw:
        return None

    parsed = urlsplit(raw)
    if parsed.scheme:
        return raw if parsed.scheme in {"http", "https"} and parsed.netloc else None
    if raw.startswith("//"):
        return None

    portal_base = config.PORTAL_API_BASE_URL.rstrip("/") + "/"
    resolved = urljoin(portal_base, raw.lstrip("/"))
    resolved_parts = urlsplit(resolved)
    if resolved_parts.scheme not in {"http", "https"} or not resolved_parts.netloc:
        return None
    return resolved


def attach_portal_profile(token: str, profile: dict[str, Any]) -> str:
    """验签门户签发的 RS256 token，并保持原始 token 不变。

    新版门户已经在 JWT 中携带展示资料；交换响应里的 profile 只用于兼容旧门户。
    外部应用没有门户私钥，不能为了补字段而重新签发门户 token。
    """
    # RS256 is signed by the portal and cannot be re-signed by this service.
    # The portal access token already contains display_name/avatar_url for the
    # new IAM claims; profile is kept as an exchange-time display fallback.
    verify_token(token)
    remembered = _normalize_profile(profile)
    if remembered:
        _remember_portal_profile(token, remembered)
    return token


def _token_cache_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalize_profile(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    source = payload.get("profile") if isinstance(payload.get("profile"), dict) else payload
    result: dict[str, Any] = {}
    for key in ("id", "user_id", "username", "display_name", "avatar_url"):
        if source.get(key) not in (None, ""):
            result[key] = source.get(key)
    avatar = normalize_portal_avatar_url(
        source.get("avatar_url")
        or source.get("avatarUrl")
        or source.get("avatar")
    )
    if avatar:
        result["avatar_url"] = avatar
    return result


def _remember_portal_profile(token: str, profile: dict[str, Any]) -> None:
    _PROFILE_CACHE[_token_cache_key(token)] = (
        time.monotonic() + config.PORTAL_PROFILE_CACHE_SEC,
        profile,
    )


def _portal_profile_seed(token: str) -> dict[str, Any] | None:
    cached = _PROFILE_CACHE.get(_token_cache_key(token))
    if cached and cached[0] > time.monotonic():
        return dict(cached[1])
    return None


def _fetch_portal_profile_sync(token: str) -> dict[str, Any]:
    url = str(config.PORTAL_PROFILE_URL or "").strip()
    if not url:
        return {}
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=5.0,
        )
    except httpx.HTTPError:
        return {}
    if response.status_code != 200:
        return {}
    try:
        payload = response.json()
    except ValueError:
        return {}
    if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
        payload = payload["data"]
    return _normalize_profile(payload)


async def get_portal_profile(token: str) -> dict[str, Any]:
    """Fetch and cache the current account profile from the portal API."""
    cached = _portal_profile_seed(token)
    if cached is not None:
        return cached

    try:
        algorithm = str(jwt.get_unverified_header(token).get("alg") or "")
    except jwt.InvalidTokenError:
        algorithm = ""
    # Local HS256 development accounts do not exist in the portal.
    if algorithm == "HS256":
        return {}

    profile = await asyncio.to_thread(_fetch_portal_profile_sync, token)
    ttl = (
        config.PORTAL_PROFILE_CACHE_SEC
        if profile
        else min(30, config.PORTAL_PROFILE_CACHE_SEC)
    )
    _PROFILE_CACHE[_token_cache_key(token)] = (
        time.monotonic() + ttl,
        profile,
    )
    return dict(profile)


async def get_current_user(request: Request) -> dict[str, Any]:
    """FastAPI 依赖：优先 Authorization 头，兜底 cookie。"""
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或登录已过期")
    user = normalize_user(verify_token(token), request)
    profile = await get_portal_profile(token)
    if profile:
        # 门户账户接口是当前展示资料的事实源；JWT 用于可靠身份和兜底。
        portal_avatar = normalize_portal_avatar_url(profile.get("avatar_url"))
        if portal_avatar:
            user["avatar_url"] = portal_avatar
        if profile.get("display_name"):
            user["display_name"] = profile["display_name"]
        if profile.get("username") and not user.get("username"):
            user["username"] = profile["username"]
    audit_context.note_actor(user)
    return user


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """兼容旧路由依赖；实际授权由全局门户权限点守卫完成。"""
    return user


async def require_admin_or_gm(user: dict = Depends(get_current_user)) -> dict:
    """兼容旧路由依赖；实际授权由全局门户权限点守卫完成。"""
    return user


def issue_token(username: str, user_id: int, roles: list[str], display_name: str = "",
                extra: dict | None = None) -> str:
    """调试登录用：按门户同款 payload 结构签发 token。"""
    import time

    now = int(time.time())
    payload = {
        "sub": username,
        "user_id": user_id,
        "roles": roles,
        "display_name": display_name or username,
        "iat": now,
        "exp": now + config.SSO_COOKIE_MAX_AGE,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)
