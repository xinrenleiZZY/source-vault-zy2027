"""认证路由：门户 SSO（一次性 code → 服务端换 token）+ 本地调试登录。

完全按《JWT接入开发指南》实现：
  GET  /api/auth/sso-redirect   302 跳门户登录页
  GET  /api/auth/sso/callback   回跳：code 换 token → 写 HttpOnly cookie → 回业务页
  GET  /api/auth/me             当前用户
  POST /api/auth/logout         清除 cookie
"""

import logging
import urllib.parse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from .. import (
    VERSION_UPDATED_AT, __version__, audit, config, hostcontrol, rbac,
    security, store,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)

_HOST_AGENT_FALLBACK_STATUSES = {500, 502, 503, 504}


def _safe_path(path: str | None) -> str:
    """只允许站内相对路径，避免开放重定向。"""
    if not path or not path.startswith("/") or path.startswith("//"):
        return "/"
    return path


def _login_error(path: str, reason: str) -> RedirectResponse:
    """SSO 失败后回到本应用登录页，避免门户回调无限循环。"""
    query = urllib.parse.urlencode({
        "redirect": _safe_path(path),
        "sso": "error",
        "reason": reason,
    })
    return RedirectResponse("/login?" + query, status_code=302)


async def _post_portal_exchange(code: str) -> tuple[int, dict]:
    """直接调用门户换取 JWT；错误响应也保留，便于给出准确提示。"""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            config.PORTAL_API_BASE_URL.rstrip("/") + "/api/auth/sso-exchange",
            json={"code": code},
        )
    try:
        payload = response.json()
    except ValueError:
        payload = {"detail": response.text[:500]}
    return response.status_code, payload if isinstance(payload, dict) else {}


async def _exchange_portal_code(code: str) -> tuple[int, dict]:
    """优先经宿主代理交换；代理不可用时由容器直连门户兜底。

    门户交换是一次性 code，只有宿主代理本身不可达或返回网关错误时才重试。
    门户已经返回 401 等业务状态时必须原样结束，不能再次消费 code。
    """
    if config.HOST_AGENT_REMOTE:
        try:
            exchange = await hostcontrol.host_agent.portal_exchange(code)
            status_code = int(exchange.get("status") or 0)
            payload = exchange.get("data") or {}
            if status_code not in _HOST_AGENT_FALLBACK_STATUSES:
                return status_code, payload if isinstance(payload, dict) else {}
            logger.warning(
                "宿主代理交换 SSO code 返回 HTTP %s，改用门户直连",
                status_code,
            )
        except hostcontrol.HostAgentError as exc:
            logger.warning("宿主代理不可用，改用门户直连交换 SSO code：%s", exc)
    return await _post_portal_exchange(code)


@router.get("/config")
async def auth_config() -> dict:
    """前端登录页用：门户地址 / 回调地址 / 是否允许本地调试登录。"""
    return {
        "version": __version__,
        "version_label": f"V{__version__}",
        "version_updated_at": VERSION_UPDATED_AT,
        "sso_login_url": config.SSO_LOGIN_URL,
        "sso_callback_url": config.SSO_CALLBACK_URL,
        "portal_api_base_url": config.PORTAL_API_BASE_URL,
        "portal_logout_url": config.PORTAL_LOGOUT_URL,
        "allow_dev_login": config.ALLOW_DEV_LOGIN,
        # 侧边栏底部用
        "developer_url": config.DEVELOPER_URL,
        "developer_name": config.DEVELOPER_NAME,
        "copyright": config.COPYRIGHT,
    }


@router.get("/sso-redirect")
async def sso_redirect(path: str = "/") -> RedirectResponse:
    target = _safe_path(path)
    callback = config.SSO_CALLBACK_URL + "?path=" + urllib.parse.quote(target, safe="")
    login_url = config.SSO_LOGIN_URL + "?redirect=" + urllib.parse.quote(callback, safe="")
    return RedirectResponse(login_url, status_code=302)


@router.get("/sso/callback")
async def sso_callback(
    request: Request,
    code: str = "",
    path: str = "/",
) -> RedirectResponse:
    target = _safe_path(path)
    ip = audit.client_ip(request)
    if not code:
        store.add_audit("", "auth.sso.login", {"path": target}, "error:missing_code", ip)
        return _login_error(target, "未收到企业门户授权码")
    try:
        status_code, payload = await _exchange_portal_code(code)
    except (httpx.HTTPError, hostcontrol.HostAgentError, ValueError):
        store.add_audit("", "auth.sso.login", {"path": target}, "error:portal_unavailable", ip)
        return _login_error(target, "企业门户暂时不可用")
    if status_code != 200:
        store.add_audit("", "auth.sso.login", {"path": target}, f"error:{status_code}", ip)
        return _login_error(target, f"企业门户认证失败（HTTP {status_code}）")
    token = (payload or {}).get("access_token")
    if not token:
        store.add_audit("", "auth.sso.login", {"path": target}, "error:missing_token", ip)
        return _login_error(target, "企业门户未返回登录凭证")
    try:
        token = security.attach_portal_profile(token, payload)
    except HTTPException:
        store.add_audit("", "auth.sso.login", {"path": target}, "error:invalid_profile", ip)
        return _login_error(target, "企业门户返回的用户信息无效")
    username = str((payload or {}).get("username") or "")
    if not username:
        try:
            username = str(
                security.normalize_user(security.verify_token(token)).get("username") or ""
            )
        except HTTPException:
            username = ""
    store.add_audit(
        username,
        "auth.sso.login",
        {"path": target},
        "ok",
        ip,
    )
    response = RedirectResponse(target, status_code=302)
    response.set_cookie(
        key=config.SSO_TOKEN_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=config.SSO_COOKIE_SECURE,
        samesite="lax",
        path="/",
        max_age=config.SSO_COOKIE_MAX_AGE,
    )
    return response


@router.get("/me")
async def me(request: Request, user: dict = Depends(rbac.require_permission)) -> dict:
    store.touch_app_user(user)
    state = getattr(request.state, "rbac", None)
    return {
        "id": user.get("id"),
        "username": user.get("username"),
        "display_name": user.get("display_name"),
        "avatar_url": user.get("avatar_url"),
        "roles": user.get("roles") or [],
        "positions": user.get("positions") or [],
        "tenant_id": user.get("tenant_id"),
        "primary_org_id": user.get("primary_org_id"),
        "permissions": sorted(
            state.permissions if state is not None else frozenset()
        ),
        "has_all_data_scope": rbac.has_all_data_scope(user),
    }


@router.post("/logout")
async def logout(response: Response, request: Request) -> dict:
    username = ""
    token = security.extract_token(request)
    if token:
        try:
            username = str(
                security.normalize_user(security.verify_token(token)).get("username") or ""
            )
        except HTTPException:
            username = ""
    store.add_audit(
        username,
        "auth.logout",
        {},
        "ok",
        audit.client_ip(request),
    )
    response.delete_cookie(config.SSO_TOKEN_COOKIE_NAME, path="/")
    return {"status": "ok"}


class DevLoginBody(BaseModel):
    username: str
    password: str


@router.post("/dev-login")
async def dev_login(body: DevLoginBody, response: Response, request: Request) -> dict:
    """本地调试登录（门户未就绪时用）。

    生产环境请把 ALLOW_DEV_LOGIN 设为 false 关闭。
    """
    if not config.ALLOW_DEV_LOGIN:
        raise HTTPException(status_code=403, detail="本地调试登录已关闭，请使用企业门户登录")
    ip = audit.client_ip(request)
    for i, u in enumerate(config.DEV_USERS):
        if u["username"] == body.username and u["password"] == body.password:
            token = security.issue_token(u["username"], i + 1, u["roles"], u["display_name"])
            response.set_cookie(
                key=config.SSO_TOKEN_COOKIE_NAME,
                value=token,
                httponly=True,
                secure=config.SSO_COOKIE_SECURE,
                samesite="lax",
                path="/",
                max_age=config.SSO_COOKIE_MAX_AGE,
            )
            store.add_audit(
                u["username"],
                "auth.login",
                {"mode": "local"},
                "ok",
                ip,
            )
            return {
                "access_token": token,
                "token_type": "bearer",
                "expires_in": config.SSO_COOKIE_MAX_AGE,
                "user": {"id": i + 1, "username": u["username"],
                         "display_name": u["display_name"], "roles": u["roles"]},
            }
    store.add_audit(
        body.username[:160],
        "auth.login",
        {"mode": "local"},
        "error:bad_credentials",
        ip,
    )
    raise HTTPException(status_code=401, detail="用户名或密码错误")
