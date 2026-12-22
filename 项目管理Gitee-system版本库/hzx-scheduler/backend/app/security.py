"""门户 JWT（RS256 + JWKS）验签。"""
from __future__ import annotations

import threading

import jwt
from jwt import PyJWKClient

from .config import settings

_jwks_lock = threading.Lock()
_jwks_client: PyJWKClient | None = None


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        with _jwks_lock:
            if _jwks_client is None:
                _jwks_client = PyJWKClient(
                    settings.portal_jwks_url,
                    cache_keys=True,
                    lifespan=300,
                )
    return _jwks_client


def verify_portal_token(token: str) -> dict:
    try:
        signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.portal_audience,
            issuer=settings.portal_issuer,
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
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise ValueError("门户令牌无效或已过期") from exc

    if not payload.get("uid") or not payload.get("tid"):
        raise ValueError("门户令牌缺少身份或租户信息")
    return payload


def allowed_roles() -> set[str]:
    return {item.strip() for item in settings.portal_allowed_roles.split(",") if item.strip()}


def enforce_allowed_roles(payload: dict) -> None:
    required = allowed_roles()
    if required and not required.intersection(set(payload.get("roles") or [])):
        raise PermissionError("当前门户角色无权访问本系统")
