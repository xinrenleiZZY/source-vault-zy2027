"""企业门户 SSO 登录、会话与当前用户。"""
from __future__ import annotations

import hmac
import secrets
import time
from urllib.parse import quote

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse

from .config import settings
from .security import enforce_allowed_roles, verify_portal_token

router = APIRouter(prefix="/api/auth", tags=["authentication"])


def safe_internal_path(raw: str | None) -> str:
    value = (raw or "/").strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    return value


def _public_user(payload: dict) -> dict:
    return {
        "uid": payload.get("uid"),
        "tenant_id": payload.get("tid"),
        "username": payload.get("sub"),
        "display_name": payload.get("display_name") or payload.get("sub"),
        "roles": payload.get("roles") or [],
        "avatar_url": payload.get("avatar_url") or "",
        "must_change_password": bool(payload.get("must_change_password")),
    }


def get_current_user(request: Request) -> dict:
    token = request.cookies.get(settings.app_session_cookie, "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    try:
        payload = verify_portal_token(token)
        enforce_allowed_roles(payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    request.state.user = payload
    return payload


@router.get("/sso-redirect")
def sso_redirect(path: str = "/"):
    target = safe_internal_path(path)
    state = secrets.token_urlsafe(32)
    callback = (
        f"{settings.sso_callback_url}"
        f"?path={quote(target, safe='')}"
        f"&state={quote(state, safe='')}"
    )
    login_url = f"{settings.portal_login_url}?redirect={quote(callback, safe='')}"
    response = RedirectResponse(login_url, status_code=302)
    response.set_cookie(
        settings.app_state_cookie,
        state,
        max_age=300,
        httponly=True,
        secure=settings.app_cookie_secure,
        samesite=settings.app_cookie_samesite,
        path="/api/auth",
    )
    return response


@router.get("/sso/callback")
def sso_callback(
    request: Request,
    code: str = "",
    path: str = "/",
    state: str = "",
):
    target = safe_internal_path(path)
    expected_state = request.cookies.get(settings.app_state_cookie, "")
    if (
        not expected_state
        or not state
        or not hmac.compare_digest(expected_state, state)
        or not code
    ):
        return RedirectResponse(
            f"/api/auth/sso-redirect?path={quote(target, safe='')}",
            status_code=302,
        )

    try:
        response = requests.post(
            f"{settings.portal_api_base_url.rstrip('/')}/api/auth/sso-exchange",
            json={"code": code},
            timeout=settings.portal_timeout_seconds,
        )
        response.raise_for_status()
        token = response.json()["access_token"]
        payload = verify_portal_token(token)
        enforce_allowed_roles(payload)
    except (requests.RequestException, KeyError, ValueError, PermissionError):
        return RedirectResponse("/login-error", status_code=302)

    max_age = max(1, int(payload["exp"] - time.time()))
    redirect = RedirectResponse(target, status_code=302)
    redirect.headers["Cache-Control"] = "no-store"
    redirect.set_cookie(
        settings.app_session_cookie,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.app_cookie_secure,
        samesite=settings.app_cookie_samesite,
        path="/",
    )
    redirect.delete_cookie(settings.app_state_cookie, path="/api/auth")
    return redirect


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return _public_user(user)


@router.post("/logout")
def logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(settings.app_session_cookie, path="/")
    response.delete_cookie(settings.app_state_cookie, path="/api/auth")
    return response


@router.get("/logout/portal")
def logout_portal():
    response = RedirectResponse(settings.portal_logout_url, status_code=302)
    response.delete_cookie(settings.app_session_cookie, path="/")
    response.delete_cookie(settings.app_state_cookie, path="/api/auth")
    return response
