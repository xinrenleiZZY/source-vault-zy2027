"""Cookie helpers shared by the IAM router and legacy auth compatibility."""
from __future__ import annotations

from fastapi import Response

from app.iam.settings import get_settings

REFRESH_COOKIE = "portal_refresh"
SESSION_COOKIE = "portal_session"


def set_auth_cookies(response: Response, refresh_token: str) -> None:
    settings = get_settings()
    kwargs = {
        "path": "/",
        "max_age": settings.refresh_ttl_seconds,
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": "lax",
    }
    if settings.cookie_domain:
        kwargs["domain"] = settings.cookie_domain
    response.set_cookie(REFRESH_COOKIE, refresh_token, **kwargs)
    response.set_cookie(
        SESSION_COOKIE,
        "1",
        path="/",
        max_age=settings.refresh_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.delete_cookie(SESSION_COOKIE, path="/")

