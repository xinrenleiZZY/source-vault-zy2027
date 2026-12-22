"""JWT signing, verification and JWKS helpers."""
from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from app.iam.settings import get_settings


class TokenError(Exception):
    """Raised when an access token cannot be accepted."""


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@lru_cache(maxsize=1)
def _keys() -> tuple[str, str, str, str, str | None, str | None]:
    settings = get_settings()
    current_private = settings.private_key_path.read_text(encoding="utf-8")
    current_public = settings.public_key_path.read_text(encoding="utf-8")
    next_private = (
        settings.next_private_key_path.read_text(encoding="utf-8")
        if settings.next_private_key_path and settings.next_private_key_path.exists()
        else None
    )
    next_public = (
        settings.next_public_key_path.read_text(encoding="utf-8")
        if settings.next_public_key_path and settings.next_public_key_path.exists()
        else None
    )
    return (
        current_private,
        current_public,
        settings.key_id,
        settings.next_key_id,
        next_private,
        next_public,
    )


def public_key_for_kid(kid: str) -> str:
    settings = get_settings()
    current_private, current_public, current_kid, next_kid, _, next_public = _keys()
    if kid == current_kid:
        return current_public
    if kid == next_kid and next_public:
        return next_public
    raise TokenError("unknown kid")


def create_access_token(principal: Any, extra: dict[str, Any] | None = None) -> tuple[str, int]:
    settings = get_settings()
    _, _, kid, _, _, _ = _keys()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(seconds=settings.access_ttl_seconds)
    payload: dict[str, Any] = {
        "iss": settings.issuer,
        "aud": settings.audience,
        "sub": principal.username,
        "display_name": principal.display_name,
        "uid": principal.user_id,
        "user_id": principal.legacy_user_id,
        "legacy_uid": principal.legacy_user_id,
        "tid": principal.tenant_id,
        "org": principal.primary_org_id,
        "roles": list(principal.role_codes),
        "pv": principal.perm_version,
        "must_change_password": bool(principal.must_change_password),
        "jti": _token_id(),
        "sid": principal.session_id,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "avatar_url": principal.avatar_url,
    }
    if extra:
        payload.update(extra)
    encoded = jwt.encode(
        payload,
        _keys()[0],
        algorithm="RS256",
        headers={"kid": kid},
    )
    return encoded, settings.access_ttl_seconds


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
    except JWTError as exc:
        raise TokenError("invalid token header") from exc
    alg = header.get("alg")
    kid = str(header.get("kid") or "")
    try:
        if alg == "RS256":
            return jwt.decode(
                token,
                public_key_for_kid(kid),
                algorithms=["RS256"],
                audience=settings.audience,
                issuer=settings.issuer,
            )
        if alg == "HS256" and settings.allow_legacy_hs256 and settings.legacy_hs256_secret:
            return jwt.decode(
                token,
                settings.legacy_hs256_secret,
                algorithms=["HS256"],
                options={"verify_aud": False, "verify_iss": False},
            )
    except ExpiredSignatureError as exc:
        raise TokenError("token expired") from exc
    except JWTError as exc:
        raise TokenError("invalid token") from exc
    raise TokenError("unsupported token algorithm")


def jwks() -> dict[str, Any]:
    settings = get_settings()
    current_private, current_public, current_kid, next_kid, _, next_public = _keys()
    del current_private
    outputs: list[dict[str, Any]] = []
    for kid, pem in ((current_kid, current_public), (next_kid, next_public)):
        if not pem:
            continue
        key = serialization.load_pem_public_key(pem.encode("utf-8"))
        if not isinstance(key, rsa.RSAPublicKey):
            continue
        numbers = key.public_numbers()
        outputs.append(
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": kid,
                "n": _b64url_uint(numbers.n),
                "e": _b64url_uint(numbers.e),
            }
        )
    del settings
    return {"keys": outputs}


def _token_id() -> str:
    import secrets

    return secrets.token_urlsafe(24)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

