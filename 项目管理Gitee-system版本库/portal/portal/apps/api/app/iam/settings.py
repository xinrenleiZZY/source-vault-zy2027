"""Runtime configuration for the IAM module."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _csv(name: str) -> tuple[str, ...]:
    return tuple(
        value.strip().rstrip("/")
        for value in os.getenv(name, "").split(",")
        if value.strip()
    )


@dataclass(frozen=True)
class IAMSettings:
    private_key_path: Path
    public_key_path: Path
    next_private_key_path: Path | None
    next_public_key_path: Path | None
    key_id: str
    next_key_id: str
    issuer: str
    audience: str
    access_ttl_seconds: int
    refresh_ttl_seconds: int
    tenant_ticket_ttl_seconds: int
    refresh_grace_seconds: int
    cookie_secure: bool
    cookie_domain: str | None
    allow_self_registration: bool
    allow_legacy_hs256: bool
    legacy_hs256_secret: str
    internal_token: str
    allowed_redirect_origins: tuple[str, ...]
    allow_registered_app_origins: bool
    redis_url: str
    principal_cache_ttl_seconds: int
    password_min_length: int
    password_max_length: int


def get_settings() -> IAMSettings:
    secrets = Path(os.getenv("IAM_SECRETS_DIR", "/run/secrets"))
    next_private = os.getenv("JWT_NEXT_PRIVATE_KEY_PATH", "").strip()
    next_public = os.getenv("JWT_NEXT_PUBLIC_KEY_PATH", "").strip()
    return IAMSettings(
        private_key_path=Path(
            os.getenv("JWT_PRIVATE_KEY_PATH", str(secrets / "jwt_private.pem"))
        ),
        public_key_path=Path(
            os.getenv("JWT_PUBLIC_KEY_PATH", str(secrets / "jwt_public.pem"))
        ),
        next_private_key_path=Path(next_private) if next_private else None,
        next_public_key_path=Path(next_public) if next_public else None,
        key_id=os.getenv("JWT_KEY_ID", "rsa-2026-11"),
        next_key_id=os.getenv("JWT_NEXT_KEY_ID", "rsa-2027-01"),
        issuer=os.getenv("JWT_ISSUER", "portal"),
        audience=os.getenv("JWT_AUDIENCE", "portal"),
        access_ttl_seconds=_int("IAM_ACCESS_TTL_SECONDS", 30 * 60),
        refresh_ttl_seconds=_int("IAM_REFRESH_TTL_SECONDS", 7 * 24 * 60 * 60),
        tenant_ticket_ttl_seconds=_int("IAM_TENANT_TICKET_TTL_SECONDS", 5 * 60),
        refresh_grace_seconds=_int("IAM_REFRESH_GRACE_SECONDS", 5),
        cookie_secure=_bool("IAM_COOKIE_SECURE", False),
        cookie_domain=os.getenv("IAM_COOKIE_DOMAIN", "").strip() or None,
        allow_self_registration=_bool("ALLOW_SELF_REGISTRATION", True),
        allow_legacy_hs256=_bool("AUTH_LEGACY_HS256_ENABLED", False),
        legacy_hs256_secret=os.getenv("JWT_SECRET", ""),
        internal_token=os.getenv("IAM_INTERNAL_TOKEN", ""),
        allowed_redirect_origins=_csv("SSO_ALLOWED_ORIGINS"),
        allow_registered_app_origins=_bool("SSO_ALLOW_REGISTERED_APPS", True),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        principal_cache_ttl_seconds=_int(
            "IAM_PRINCIPAL_CACHE_TTL_SECONDS", 300
        ),
        password_min_length=_int("PASSWORD_MIN_LENGTH", 8),
        password_max_length=_int("PASSWORD_MAX_LENGTH", 24),
    )

