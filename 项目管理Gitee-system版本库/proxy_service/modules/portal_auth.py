# -*- coding: utf-8 -*-
"""Portal SSO helpers using the RS256 + JWKS protocol."""
import hashlib
import logging
import re
import secrets
import threading
import time
from urllib.parse import urljoin, urlencode

import jwt
import requests
from jwt import PyJWKClient

from . import config, storage, user_manager

logger = logging.getLogger(__name__)

_PORTAL_LINK_KEY = "lx:portal_link:{username}"
_PORTAL_ID_LINK_KEY = "lx:portal_link:tid:{tid}:uid:{uid}"
_PORTAL_ME_CACHE_KEY = "lx:portal_me:{token_hash}"

_jwks_client = None
_jwks_lock = threading.Lock()


def enabled():
    return bool(config.PORTAL_ENABLED and config.PORTAL_API_BASE_URL)


def _origin(base=None):
    value = (base or config.PORTAL_API_BASE_URL or "").rstrip("/")
    if value.endswith("/api"):
        value = value[:-4]
    return value


def _api_url(path, base=None):
    path = "/" + str(path or "").lstrip("/")
    return _origin(base) + "/api" + path


def _request(method, path, token="", **kwargs):
    headers = kwargs.pop("headers", {}) or {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(
        method,
        _api_url(path),
        headers=headers,
        timeout=config.PORTAL_TIMEOUT,
        **kwargs,
    )
    if response.status_code == 401:
        raise PermissionError("企业门户登录已过期")
    if response.status_code >= 400:
        message = response.text[:300]
        try:
            data = response.json()
            message = data.get("detail") or data.get("message") or message
        except Exception:
            pass
        raise RuntimeError(f"企业门户请求失败（HTTP {response.status_code}）: {message}")
    try:
        return response.json()
    except ValueError:
        return {"ok": True}


def reset_jwks_cache():
    global _jwks_client
    with _jwks_lock:
        _jwks_client = None


def _get_jwks_client():
    global _jwks_client
    if _jwks_client is None:
        with _jwks_lock:
            if _jwks_client is None:
                _jwks_client = PyJWKClient(
                    config.PORTAL_JWKS_URL,
                    cache_keys=True,
                    lifespan=300,
                )
    return _jwks_client


def verify_portal_token(token: str) -> dict:
    """Verify a portal access token locally, allowing RS256 only."""
    if not isinstance(token, str) or not token.strip():
        raise ValueError("门户令牌为空")
    token = token.strip()
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise ValueError("门户令牌格式无效") from exc
    if header.get("alg") != "RS256":
        raise ValueError("门户令牌算法不受支持")
    if not header.get("kid"):
        raise ValueError("门户令牌缺少签名密钥标识")

    last_error = None
    for attempt in range(2):
        try:
            signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=config.PORTAL_AUDIENCE,
                issuer=config.PORTAL_ISSUER,
                leeway=config.PORTAL_JWT_LEEWAY_SECONDS,
                options={
                    "require": [
                        "exp",
                        "iat",
                        "iss",
                        "aud",
                        "sub",
                        "uid",
                        "tid",
                        "sid",
                        "pv",
                        "jti",
                    ]
                },
            )
            if not payload.get("uid") or not payload.get("tid"):
                raise ValueError("门户令牌缺少身份或租户信息")
            return payload
        except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
            last_error = exc
            if attempt == 0:
                reset_jwks_cache()
                continue
            break
    raise ValueError("门户令牌无效或已过期") from last_error


def _normalize_roles(roles):
    normalized = []
    for role in roles or []:
        if isinstance(role, dict):
            code = role.get("role_code") or role.get("code") or role.get("name")
        else:
            code = role
        if code and code not in normalized:
            normalized.append(str(code))
    return normalized


def normalize_identity(payload, current=None):
    current = current if isinstance(current, dict) else {}
    uid = payload.get("uid") or current.get("uid")
    tid = payload.get("tid") or current.get("tenant_id")
    username = (
        payload.get("sub")
        or current.get("username")
        or payload.get("portal_username")
        or ""
    )
    display_name = (
        payload.get("display_name")
        or current.get("display_name")
        or username
    )
    roles = _normalize_roles(payload.get("roles") or current.get("roles"))
    return {
        "id": current.get("id") or payload.get("id") or payload.get("user_id"),
        "uid": uid,
        "tid": tid,
        "tenant_id": tid,
        "tenant_code": current.get("tenant_code", ""),
        "sub": username,
        "username": username,
        "display_name": display_name,
        "avatar_url": payload.get("avatar_url") or current.get("avatar_url") or "",
        "roles": roles,
        "permissions": current.get("permissions") or [],
        "must_change_password": bool(
            payload.get("must_change_password", current.get("must_change_password", False))
        ),
        "pv": payload.get("pv"),
        "sid": payload.get("sid"),
        "jti": payload.get("jti"),
        "exp": payload.get("exp"),
        "iat": payload.get("iat"),
    }


def exchange_code(code):
    data = _request("POST", "/auth/sso-exchange", json={"code": code})
    token = data.get("access_token")
    if not token:
        raise RuntimeError("企业门户未返回 access_token")
    payload = verify_portal_token(token)
    identity = normalize_identity(payload, data)
    return {**data, "claims": payload, "identity": identity}


def authorize_sso(token, redirect_url=""):
    verify_portal_token(token)
    body = {}
    if redirect_url:
        body["redirect"] = redirect_url
    return _request(
        "POST",
        "/auth/sso-authorize",
        token=token,
        json=body,
    ).get("sso_code", "")


def get_me(token, use_cache=True):
    """Validate locally, then optionally confirm session state with portal."""
    payload = verify_portal_token(token)
    local = normalize_identity(payload)
    if not config.PORTAL_REMOTE_INTROSPECTION:
        return local

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cache_key = _PORTAL_ME_CACHE_KEY.format(token_hash=token_hash)
    if use_cache:
        cached = storage.get_json(cache_key)
        if cached:
            return cached
    try:
        remote = _request("GET", "/v1/iam/auth/me", token=token)
    except PermissionError:
        raise
    except requests.RequestException as exc:
        # A locally valid JWT remains usable during a short portal outage.
        logger.warning(f"门户实时身份校验暂不可用，使用本地 JWT claims: {exc}")
        return local
    identity = normalize_identity(payload, remote)
    storage.set_json(cache_key, identity, ttl=config.PORTAL_ME_CACHE_SECONDS)
    return identity


def logout_all(token):
    verify_portal_token(token)
    return _request("POST", "/v1/iam/auth/logout-all", token=token, json={})


def _proxy_user_id(tenant_id, portal_uid):
    normalized = re.sub(
        r"[^0-9A-Za-z_\u4e00-\u9fff.-]",
        "_",
        f"{tenant_id}_{portal_uid}",
    )
    return ("portal_" + normalized)[:80] or ("portal_" + secrets.token_hex(6))


def ensure_proxy_user(portal_user):
    """Link portal uid+tenant to an internal proxy user."""
    portal_user = normalize_identity(portal_user)
    portal_uid = str(portal_user.get("uid") or "").strip()
    tenant_id = str(portal_user.get("tid") or "").strip()
    username = str(portal_user.get("username") or "").strip()
    if not portal_uid or not tenant_id:
        raise ValueError("企业门户用户缺少 uid 或租户 tid")

    identity_key = _PORTAL_ID_LINK_KEY.format(tid=tenant_id, uid=portal_uid)
    linked = storage.get_key(identity_key)
    if not (linked and storage.get_key(f"lx:user:{linked}")):
        legacy_key = _PORTAL_LINK_KEY.format(username=username) if username else ""
        legacy_user_id = storage.get_key(legacy_key) if legacy_key else None
        legacy_profile = (
            storage.get_json(f"lx:user:{legacy_user_id}")
            if legacy_user_id
            else {}
        ) or {}
        legacy_uid = legacy_profile.get("portal_uid")
        legacy_tid = legacy_profile.get("portal_tenant_id")
        if (
            legacy_user_id
            and (not legacy_uid or str(legacy_uid) == portal_uid)
            and (not legacy_tid or str(legacy_tid) == tenant_id)
        ):
            linked = legacy_user_id
        else:
            linked = _proxy_user_id(tenant_id, portal_uid)
            if not storage.get_key(f"lx:user:{linked}"):
                user_manager.create_user(
                    linked,
                    secrets.token_urlsafe(32),
                    real_name=str(portal_user.get("display_name") or username),
                    company_id="",
                    uid="",
                )
        storage.set_key(identity_key, linked)
        if legacy_key:
            storage.set_key(legacy_key, linked)

    profile = storage.get_json(f"lx:user:{linked}") or {}
    profile.update({
        "user_id": linked,
        "real_name": portal_user.get("display_name") or username,
        "portal_uid": portal_uid,
        "portal_user_id": portal_user.get("id") or portal_user.get("user_id"),
        "portal_tenant_id": tenant_id,
        "portal_username": username,
        "portal_roles": portal_user.get("roles") or [],
        "portal_avatar_url": portal_user.get("avatar_url") or "",
        "portal_linked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "status": "active",
    })
    storage.set_json(f"lx:user:{linked}", profile)
    return linked


def cookie_max_age(payload):
    try:
        remaining = int(float(payload.get("exp")) - time.time())
    except (TypeError, ValueError):
        remaining = config.PORTAL_SESSION_MAX_AGE
    return max(1, min(remaining, config.PORTAL_SESSION_MAX_AGE))


def login_url(callback_url):
    separator = "&" if "?" in config.PORTAL_LOGIN_URL else "?"
    return config.PORTAL_LOGIN_URL + separator + urlencode({"redirect": callback_url})


def absolute_avatar_url(value):
    value = str(value or "").strip()
    if not value:
        return ""
    if value.startswith(("http://", "https://")):
        return value
    return urljoin(_origin() + "/", value.lstrip("/"))
