# -*- coding: utf-8 -*-
"""
领星API代理服务（多用户版）- 主入口

启动: python proxy_service.py

核心流程（模式B：账号密码自动登录）：
  1. 用户注册代理账号 → 2. 调用 /api/auth/login 提供一次领星账号密码
  → 3. 服务端 CDP 自动登录领星并捕获 auth-token/company_id/uid
  → 4. 后续 /api/proxy 调用自动携带该用户登录态，支持自动翻页
"""
import logging
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from logging.handlers import RotatingFileHandler

from flask import Flask, request, jsonify, Response, g, redirect, make_response, stream_with_context
from flask_cors import CORS

from modules import (
    config, user_manager, token_manager, quota_manager, log_manager,
    proxy_engine, task_manager, portal_auth,
)

logging.basicConfig(level=getattr(logging, config.LOG_LEVEL if hasattr(config, "LOG_LEVEL") else "INFO", logging.INFO),
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("proxy_service")

RUNTIME_LOG_FILE = os.path.join(config.LOG_DIR, "proxy_service.log")
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class _PlainLogFormatter(logging.Formatter):
    def format(self, record):
        return _ANSI_ESCAPE_RE.sub("", super().format(record))


def _configure_runtime_log():
    """Add a rotating UTF-8 file handler alongside the console output."""
    root = logging.getLogger()
    for handler in root.handlers:
        if getattr(handler, "_lx_runtime_handler", False):
            return handler
    try:
        handler = RotatingFileHandler(
            RUNTIME_LOG_FILE,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        handler.setFormatter(_PlainLogFormatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        ))
        handler._lx_runtime_handler = True
        root.addHandler(handler)
        return handler
    except Exception as exc:
        logger.warning(f"运行日志文件初始化失败: {exc}")
        return None


_configure_runtime_log()

app = Flask(__name__)
CORS(app)

AUTH_FREE_ROUTES = ("/health", "/api/user/register", "/api/user/login")


def _json(success: bool, **kwargs):
    resp = {"success": success}
    resp.update(kwargs)
    return jsonify(resp)


def _stream_spooled_result(result: dict, task_id: str, status_code: int = 200):
    """Stream an auto-pagination JSON array directly from disk."""
    data_path = result.get("_data_file")
    if not data_path or not os.path.isfile(data_path):
        return _json(
            False,
            task_id=task_id,
            error="result_spool_missing",
            message="自动分页结果临时文件不存在",
        ), 500

    metadata = {"success": bool(result.get("success")), "task_id": task_id}
    metadata.update({
        key: value
        for key, value in result.items()
        if key not in ("success", "_data_file", "_data_size")
    })
    raw_meta = json.dumps(metadata, ensure_ascii=False)
    prefix = (raw_meta[:-1] + ',"data":').encode("utf-8")

    def generate():
        try:
            yield prefix
            with open(data_path, "rb") as handle:
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    yield chunk
            yield b"}"
        finally:
            try:
                os.unlink(data_path)
            except OSError:
                pass

    return Response(
        stream_with_context(generate()),
        status=status_code,
        mimetype="application/json",
    )


def _get_auth_headers():
    user_id = request.headers.get("X-User-Id", "")
    user_token = request.headers.get("X-User-Token", "")
    return user_id, user_token


def _portal_cookie_token():
    if not portal_auth.enabled():
        return ""
    token = (request.cookies.get(config.PORTAL_TOKEN_COOKIE_NAME) or "").strip()
    if not token:
        authorization = (request.headers.get("Authorization") or "").strip()
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
    return token


def _portal_identity(use_cache=True):
    if hasattr(g, "portal_identity"):
        return g.portal_identity
    token = _portal_cookie_token()
    if not token:
        g.portal_identity = None
        return None
    try:
        me = portal_auth.get_me(token, use_cache=use_cache)
        proxy_user_id = portal_auth.ensure_proxy_user(me)
        g.portal_identity = {
            "token": token,
            "me": me,
            "proxy_user_id": proxy_user_id,
        }
        return g.portal_identity
    except Exception as exc:
        logger.warning(f"企业门户身份校验失败: {exc}")
        g.portal_identity = None
        return None


def _require_auth():
    """校验请求头 X-User-Id / X-User-Token，失败返回 None"""
    user_id, user_token = _get_auth_headers()
    if user_id and user_token and user_manager.validate_user_token(user_id, user_token):
        return user_id, None
    portal = _portal_identity()
    if portal:
        return portal["proxy_user_id"], None
    if not user_id or not user_token:
        return None, _json(
            False,
            error="unauthorized",
            message="请登录企业门户，或提供 X-User-Id 和 X-User-Token",
        )
    return None, _json(False, error="unauthorized", message="用户Token无效或已过期，请重新登录")


# ═══════════════════════ 健康检查 ═══════════════════════

@app.route("/")
def index():
    """管理仪表盘页面"""
    if portal_auth.enabled() and not _portal_identity(use_cache=False):
        target = _safe_local_path("/")
        response = redirect(
            "/api/auth/sso-redirect?path="
            + urllib.parse.quote(target, safe="")
        )
        response.headers["Cache-Control"] = "no-store"
        return response
    response = app.make_response(app.send_static_file("index.html"))
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.route("/docs")
def docs():
    """开发文档页面（DeepSeek 风格，多语言接入示例）"""
    return app.send_static_file("docs.html")


@app.route("/health")
def health():
    from modules import storage, browser_auth
    # CDP 浏览器连接状态（断连时服务仍可服务已缓存 token 的请求）
    browser_ok = False
    browser_detail = ""
    try:
        browser_ok = browser_auth.check_browser_health()
    except Exception as e:
        browser_detail = str(e)[:120]
    storage_state = storage.storage_status()
    redis_ok = bool(storage_state.get("redis", {}).get("available"))
    healthy = bool(browser_ok and redis_ok)
    return _json(True, status="healthy" if healthy else "degraded",
                 service="LingXing Proxy (Multi-User)",
                 timestamp=time.strftime("%Y-%m-%dT%H:%M:%S"),
                 redis=redis_ok,
                 storage=storage_state,
                 browser={"connected": browser_ok, "detail": browser_detail})


# ═══════════════════════ 企业门户 SSO / 通知 ═══════════════════════

def _safe_local_path(path):
    path = str(path or "/").strip()
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path


def _portal_callback_url():
    configured = (config.PORTAL_SSO_CALLBACK_URL or "").strip()
    if configured:
        return configured
    return request.url_root.rstrip("/") + "/api/auth/sso/callback"


def _set_portal_cookie(response, token, max_age=None):
    response.set_cookie(
        key=config.PORTAL_TOKEN_COOKIE_NAME,
        value=token,
        max_age=max_age or config.PORTAL_SESSION_MAX_AGE,
        httponly=True,
        secure=config.PORTAL_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return response


def _set_portal_state_cookie(response, state):
    response.set_cookie(
        key=config.PORTAL_STATE_COOKIE_NAME,
        value=state,
        max_age=config.PORTAL_STATE_MAX_AGE,
        httponly=True,
        secure=config.PORTAL_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return response


def _clear_portal_state_cookie(response):
    response.delete_cookie(
        config.PORTAL_STATE_COOKIE_NAME,
        path="/",
        secure=config.PORTAL_COOKIE_SECURE,
        samesite="lax",
    )
    return response


def _clear_portal_cookie(response):
    response.delete_cookie(
        config.PORTAL_TOKEN_COOKIE_NAME,
        path="/",
        secure=config.PORTAL_COOKIE_SECURE,
        samesite="lax",
    )
    return _clear_portal_state_cookie(response)


@app.route("/api/portal/status", methods=["GET"])
def api_portal_status():
    return _json(
        True,
        enabled=portal_auth.enabled(),
        portal_web_url=config.PORTAL_WEB_URL,
        portal_public_base_url=config.PORTAL_PUBLIC_BASE_URL,
        portal_api_url=config.PORTAL_API_BASE_URL,
        callback_url=_portal_callback_url() if portal_auth.enabled() else "",
        jwt={
            "algorithm": "RS256",
            "jwks_url": config.PORTAL_JWKS_URL,
            "issuer": config.PORTAL_ISSUER,
            "audience": config.PORTAL_AUDIENCE,
        },
    )


@app.route("/api/auth/sso-redirect", methods=["GET"])
@app.route("/api/portal/sso-redirect", methods=["GET"])
def api_portal_sso_redirect():
    if not portal_auth.enabled():
        return _json(False, error="portal_disabled", message="企业门户 SSO 未启用"), 503
    path = _safe_local_path(request.args.get("path", "/"))
    state = secrets.token_urlsafe(32)
    callback_base = _portal_callback_url()
    callback = (
        callback_base
        + "?path=" + urllib.parse.quote(path, safe="")
        + "&state=" + urllib.parse.quote(state, safe="")
    )

    # If the browser already has a portal session, issue a one-time code without
    # forcing the user to enter the portal password again.
    current_token = _portal_cookie_token()
    if current_token:
        try:
            code = portal_auth.authorize_sso(
                current_token,
                redirect_url=callback_base,
            )
            if code:
                response = redirect(
                    callback + "&code=" + urllib.parse.quote(code, safe="")
                )
                return _set_portal_state_cookie(response, state)
        except Exception as exc:
            logger.info(f"门户免密授权不可用，改走登录页: {exc}")

    response = redirect(portal_auth.login_url(callback))
    return _set_portal_state_cookie(response, state)


@app.route("/api/auth/sso/callback", methods=["GET"])
@app.route("/api/portal/sso/callback", methods=["GET"])
def api_portal_sso_callback():
    if not portal_auth.enabled():
        return _json(False, error="portal_disabled", message="企业门户 SSO 未启用"), 503
    code = (request.args.get("code") or "").strip()
    path = _safe_local_path(request.args.get("path", "/"))
    state = (request.args.get("state") or "").strip()
    expected_state = (request.cookies.get(config.PORTAL_STATE_COOKIE_NAME) or "").strip()
    if not state or not expected_state or not hmac.compare_digest(expected_state, state):
        logger.warning("企业门户 SSO state 校验失败")
        response = redirect(
            "/api/auth/sso-redirect?path=" + urllib.parse.quote(path, safe="")
        )
        return _clear_portal_state_cookie(response)
    if not code:
        response = redirect(
            "/api/auth/sso-redirect?path=" + urllib.parse.quote(path, safe="")
        )
        return _clear_portal_state_cookie(response)
    try:
        data = portal_auth.exchange_code(code)
        identity = data["identity"]
        portal_auth.ensure_proxy_user(identity)
        response = redirect(path)
        response.headers["Cache-Control"] = "no-store"
        max_age = portal_auth.cookie_max_age(data["claims"])
        _set_portal_cookie(response, data["access_token"], max_age=max_age)
        response.delete_cookie(config.PORTAL_STATE_COOKIE_NAME, path="/")
        return response
    except Exception as exc:
        logger.error(f"企业门户 SSO 回调失败: {exc}")
        response = make_response(
            _json(False, error="portal_sso_failed", message="企业门户登录失败，请重新登录")
        )
        response.status_code = 401
        response.headers["Cache-Control"] = "no-store"
        return _clear_portal_cookie(response)


@app.route("/api/auth/me", methods=["GET"])
@app.route("/api/portal/me", methods=["GET"])
def api_portal_me():
    if not portal_auth.enabled():
        return _json(True, authenticated=False, enabled=False)
    identity = _portal_identity(use_cache=False)
    if not identity:
        response = make_response(_json(
            False, authenticated=False, enabled=True,
            error="unauthorized", message="未登录企业门户",
        ))
        response.status_code = 401
        return _clear_portal_cookie(response)
    me = identity["me"]
    return _json(
        True,
        enabled=True,
        authenticated=True,
        user_id=identity["proxy_user_id"],
        uid=me.get("uid"),
        tenant_id=me.get("tenant_id") or me.get("tid"),
        username=me.get("username", ""),
        display_name=me.get("display_name") or me.get("username", ""),
        avatar_url=portal_auth.absolute_avatar_url(me.get("avatar_url", "")),
        roles=me.get("roles") or [],
        permissions=me.get("permissions") or [],
        portal_web_url=config.PORTAL_WEB_URL,
        profile_url=config.PORTAL_PUBLIC_BASE_URL.rstrip("/") + "/settings",
    )


@app.route("/api/portal/sync", methods=["POST"])
def api_portal_sync():
    identity = _portal_identity(use_cache=False)
    if not identity:
        return _json(False, error="unauthorized", message="未登录企业门户"), 401
    me = identity["me"]
    user_id = portal_auth.ensure_proxy_user(me)
    return _json(
        True,
        message="门户账号已同步",
        user_id=user_id,
        username=me.get("username", ""),
        display_name=me.get("display_name") or me.get("username", ""),
    )


@app.route("/api/auth/logout", methods=["POST"])
@app.route("/api/portal/logout", methods=["POST"])
def api_portal_logout():
    response = make_response(_json(True, message="已退出本系统"))
    response.headers["Cache-Control"] = "no-store"
    return _clear_portal_cookie(response)


@app.route("/api/auth/logout/portal", methods=["GET"])
@app.route("/logout/portal", methods=["GET"])
def api_portal_logout_portal():
    response = redirect(config.PORTAL_LOGOUT_URL)
    response.headers["Cache-Control"] = "no-store"
    return _clear_portal_cookie(response)


@app.route("/api/auth/logout-all", methods=["POST"])
def api_portal_logout_all():
    token = _portal_cookie_token()
    if token:
        try:
            portal_auth.logout_all(token)
        except Exception as exc:
            logger.warning(f"门户全设备退出失败: {exc}")
            return _json(False, error="portal_logout_failed",
                         message="退出全部设备失败，请稍后重试"), 502
    response = make_response(_json(True, message="已退出全部门户设备"))
    return _clear_portal_cookie(response)


def _require_portal_token():
    token = _portal_cookie_token()
    if not token:
        response = make_response(
            _json(False, error="unauthorized", message="未登录企业门户")
        )
        response.status_code = 401
        return "", _clear_portal_cookie(response)
    try:
        portal_auth.verify_portal_token(token)
    except ValueError:
        response = make_response(
            _json(False, error="unauthorized", message="门户登录已过期")
        )
        response.status_code = 401
        return "", _clear_portal_cookie(response)
    return token, None


@app.route("/api/portal/notifications", methods=["GET"])
def api_portal_notifications():
    token, error = _require_portal_token()
    if error:
        return error
    try:
        limit = int(request.args.get("limit", 100))
    except ValueError:
        limit = 100
    try:
        return jsonify({"success": True, **portal_auth.notifications(token, limit)})
    except PermissionError as exc:
        return _json(False, error="unauthorized", message=str(exc)), 401
    except Exception as exc:
        return _json(False, error="portal_unavailable", message=str(exc)), 502


@app.route("/api/portal/notifications/read-all", methods=["POST"])
def api_portal_notifications_read_all():
    token, error = _require_portal_token()
    if error:
        return error
    try:
        return _json(True, **portal_auth.notification_action(token, "read-all"))
    except Exception as exc:
        return _json(False, error="portal_unavailable", message=str(exc)), 502


@app.route("/api/portal/notifications/<notification_id>/read", methods=["POST"])
def api_portal_notification_read(notification_id):
    token, error = _require_portal_token()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    try:
        return _json(
            True,
            **portal_auth.notification_action(
                token, "read", notification_id, {"read": bool(data.get("read", True))}
            ),
        )
    except Exception as exc:
        return _json(False, error="portal_unavailable", message=str(exc)), 502


@app.route("/api/portal/notifications/<notification_id>/acknowledge", methods=["POST"])
def api_portal_notification_acknowledge(notification_id):
    token, error = _require_portal_token()
    if error:
        return error
    try:
        return _json(
            True,
            **portal_auth.notification_action(
                token, "acknowledge", notification_id, {}
            ),
        )
    except Exception as exc:
        return _json(False, error="portal_unavailable", message=str(exc)), 502


# ═══════════════════════ 用户管理 ═══════════════════════

@app.route("/api/user/register", methods=["POST"])
def user_register():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    password = data.get("password") or ""
    try:
        result = user_manager.create_user(user_id, password,
                                          company_id=data.get("company_id", ""),
                                          uid=data.get("uid", ""),
                                          real_name=(data.get("real_name") or "").strip())
        return _json(True, message="用户创建成功", user_id=result["user_id"])
    except ValueError as e:
        return _json(False, error="register_failed", message=str(e))


@app.route("/api/user/login", methods=["POST"])
def user_login():
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    password = data.get("password") or ""
    try:
        result = user_manager.authenticate_user(user_id, password)
        return _json(True, message="登录成功", **result)
    except ValueError as e:
        return _json(False, error="login_failed", message=str(e))


@app.route("/api/user/logout", methods=["POST"])
def user_logout():
    user_id, err = _require_auth()
    if err:
        return err
    if not user_manager.logout_user(user_id, request.headers.get("X-User-Token", "")):
        return _json(False, error="logout_failed", message="登出失败")
    # 清理该用户的领星登录态（context 按账号共享，保留）
    try:
        from modules import browser_auth
        browser_auth.logout_browser(user_id)
    except Exception:
        pass
    return _json(True, message="登出成功")


@app.route("/api/user/info", methods=["GET"])
def user_info():
    user_id, err = _require_auth()
    if err:
        return err
    try:
        info = user_manager.get_user_info(user_id)
        return _json(True, **info)
    except ValueError as e:
        return _json(False, error="user_not_found", message=str(e))


# ═══════════════════════ 用户管理（增删改查） ═══════════════════════

@app.route("/api/user/update", methods=["POST"])
def user_update():
    """更新用户信息（真实姓名/company_id/uid/状态/密码）。可更新自己，或由任意已登录用户更新任意用户（管理功能）。"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    target = (data.get("user_id") or user_id).strip()
    try:
        info = user_manager.update_user(
            target, **{k: data[k] for k in ("real_name", "company_id", "uid", "status", "password") if k in data})
        return _json(True, message="用户更新成功", **info)
    except ValueError as e:
        return _json(False, error="update_failed", message=str(e))


@app.route("/api/user/list", methods=["GET"])
def user_list():
    """列出所有用户（管理功能）"""
    user_id, err = _require_auth()
    if err:
        return err
    users = user_manager.list_users()
    return _json(True, users=users, count=len(users))


@app.route("/api/user/delete", methods=["POST"])
def user_delete():
    """删除用户（管理功能）"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    target = (data.get("user_id") or "").strip()
    if not target:
        return _json(False, error="invalid_params", message="请提供要删除的 user_id")
    if target == user_id:
        return _json(False, error="forbidden", message="不能删除自己")
    try:
        user_manager.delete_user(target)
        return _json(True, message=f"用户 {target} 已删除")
    except ValueError as e:
        return _json(False, error="delete_failed", message=str(e))


# ═══════════════════════ 领星自动登录（模式B核心） ═══════════════════════

@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    """用户提供一次领星账号密码，服务端自动登录并捕获登录态

    请求体: {"username": "...", "password": "..."}
    """
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return _json(False, error="invalid_params", message="请提供领星账号 username 和 password")

    try:
        from modules import browser_auth
        state = browser_auth.auto_login(user_id, username, password)
        if isinstance(state, dict) and state.get("two_factor_required"):
            return _json(False, error="two_factor_required", two_factor_required=True,
                         verify_session=state.get("verify_session"),
                         masked_contact=state.get("masked_contact", ""),
                         message=f"账号需二次验证：验证码已发送至 {state.get('masked_contact', '绑定手机')}，"
                                 f"请调用 /api/auth/verify 提交验证码")
        return _json(True, message="自动登录成功，领星登录态已保存",
                     user_id=user_id, **state)
    except Exception as e:
        logger.error(f"用户 {user_id} 自动登录失败: {e}")
        # 该账号此前已绑定且登录态仍在时，调用方（兜底通道等）可直接走 /api/proxy，
        # 不必因一次自动登录失败而整体中断
        existing_bound = False
        try:
            from modules import token_manager
            existing_bound = any(
                a.get("username") == username and a.get("has_token")
                for a in token_manager.list_accounts(user_id))
        except Exception:
            pass
        if existing_bound:
            return _json(False, error="auth_login_failed", existing_bound=True,
                         message=f"自动登录失败: {e}；该账号此前已绑定且登录态仍在，"
                                 f"可直接调用 /api/proxy（需刷新登录态时重试 /api/auth/login）")
        return _json(False, error="auth_login_failed", existing_bound=False,
                     message=f"自动登录失败: {e}（请确认浏览器已启动且账号密码正确）")


@app.route("/api/auth/verify", methods=["POST"])
def auth_verify():
    """提交二次验证码，继续被挂起的自动登录：{verify_session, code}"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    session_id = (data.get("verify_session") or "").strip()
    code = (data.get("code") or "").strip()
    if not session_id or not code:
        return _json(False, error="invalid_params", message="请提供 verify_session 和 code")
    from modules import browser_auth
    try:
        result = browser_auth.submit_2fa_code(session_id, code)
        return _json(True, message="二次验证通过，领星登录态已保存",
                     user_id=user_id, **result)
    except Exception as e:
        logger.error(f"用户 {user_id} 二次验证提交失败: {e}")
        return _json(False, error="verify_failed", message=str(e))


@app.route("/api/auth/accounts", methods=["GET"])
def auth_accounts():
    """列出当前用户已绑定的领星账号（多账号管理），含各账号独立浏览器 CDP 端口"""
    user_id, err = _require_auth()
    if err:
        return err
    accounts = token_manager.list_accounts(user_id)
    current = token_manager.get_current_account(user_id)
    # 全局可用账号（所有已登录的领星账号，供调用面板直连选择）
    available = token_manager.list_all_accounts()
    # 每个账号的独立浏览器端口
    from modules import account_browser
    port_base = config.CDP_PORT_BASE
    own_usernames = {a.get("username", "") for a in accounts}
    for acct in accounts:
        username = acct.get("username", "")
        acct["is_own"] = True
        acct["is_current"] = bool(username and username == current)
        if not username:
            acct["cdp_port"] = None
            acct["browser_online"] = False
            continue
        acct_key = f"lx_account:{username}"
        try:
            detail = account_browser.describe_account_fast(acct_key)
            acct["cdp_port"] = detail.get("port")
            acct["browser_online"] = detail.get("online", False)
            acct["browser_headless"] = detail.get("headless")
        except Exception as e:
            acct["cdp_port"] = None
            acct["browser_online"] = False
            acct["browser_error"] = str(e)[:100]
        from modules import browser_auth
        mfa_status = browser_auth.get_mfa_status(username)
        acct.update(mfa_status)
        acct["mfa_configured"] = bool(mfa_status.get("configured"))
        acct["mfa_algorithm"] = mfa_status.get("algorithm", "")
    # 全局账号同样附带归属、端口和浏览器状态，供网页统一展示。
    for acct in available:
        username = acct.get("username", "")
        acct["is_own"] = username in own_usernames
        acct["is_current"] = bool(username and username == current)
        if not username:
            acct["cdp_port"] = None
            acct["browser_online"] = False
            continue
        try:
            detail = account_browser.describe_account_fast(f"lx_account:{username}")
            acct["cdp_port"] = detail.get("port")
            acct["browser_online"] = detail.get("online", False)
            acct["browser_headless"] = detail.get("headless")
        except Exception as e:
            acct["cdp_port"] = None
            acct["browser_online"] = False
            acct["browser_error"] = str(e)[:100]
        from modules import browser_auth
        mfa_status = browser_auth.get_mfa_status(username)
        acct.update(mfa_status)
        acct["mfa_configured"] = bool(mfa_status.get("configured"))
        acct["mfa_algorithm"] = mfa_status.get("algorithm", "")
    return _json(True, user_id=user_id, accounts=accounts,
                 current_account=current, count=len(accounts),
                 available_accounts=available, available_count=len(available),
                 cdp_port_base=port_base)


@app.route("/api/auth/switch", methods=["POST"])
def auth_switch():
    """切换当前领星账号：{"username": "..."} 或 {"company_id": "..."}
    同一公司多账号（company_id 相同）时用 username 精确指定。
    """
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    account_ref = (data.get("username") or data.get("company_id") or "").strip()
    if not account_ref:
        return _json(False, error="invalid_params", message="请提供 username 或 company_id")
    try:
        acct = token_manager.switch_account(user_id, account_ref)
        acct_resp = {k: v for k, v in acct.items() if k != "user_id"}
        return _json(True, message=f"已切换到领星账号 {acct.get('username') or account_ref}",
                     user_id=user_id, **acct_resp)
    except ValueError as e:
        return _json(False, error="switch_failed", message=str(e))


@app.route("/api/auth/refresh", methods=["POST"])
def auth_refresh():
    """手动触发 token 刷新（使用已保存的领星账号密码）"""
    user_id, err = _require_auth()
    if err:
        return err
    try:
        from modules import browser_auth
        state = browser_auth.refresh_token(user_id)
        if state:
            return _json(True, message="token 刷新成功", user_id=user_id, **state)
        return _json(False, error="no_credentials", message="用户无保存的领星凭证，请先调用 /api/auth/login")
    except Exception as e:
        logger.error(f"用户 {user_id} 手动刷新失败: {e}")
        return _json(False, error="refresh_failed", message=str(e))


# ═══════════════════════ 登录态定时检测（看门狗） ═══════════════════════

@app.route("/api/auth/status", methods=["GET"])
def auth_status():
    """查看所有领星账号的登录态检测状态（每小时自动检测结果）"""
    user_id, err = _require_auth()
    if err:
        return err
    from modules import login_watchdog
    statuses = login_watchdog.get_statuses()
    return _json(
        True,
        user_id=user_id,
        enabled=config.LOGIN_CHECK_ENABLED,
        interval=config.LOGIN_CHECK_INTERVAL,
        startup_delay=config.LOGIN_CHECK_STARTUP_DELAY,
        recovery=config.LOGIN_CHECK_RECOVERY,
        probe_urls=config.LOGIN_CHECK_PROBE_URLS,
        next_check_at=login_watchdog.get_next_check_at(),
        statuses=statuses,
        count=len(statuses),
    )


@app.route("/api/auth/check", methods=["POST"])
def auth_check():
    """手动触发登录态检测：
    {} → 全量后台检测（立即返回，稍后查 /api/auth/status）
    {"username": "..."} → 同步检测单个账号（探测+自动恢复，可能耗时数分钟）
    """
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    from modules import login_watchdog
    if username:
        try:
            st = login_watchdog.check_one(username)
            response = dict(st or {})
            message = response.pop("message", "检测完成")
            return _json(True, message=message, username=username, **response)
        except ValueError as e:
            return _json(False, error="account_not_found", message=str(e))
    threading.Thread(target=login_watchdog.check_all,
                     name="manual-login-check", daemon=True).start()
    return _json(True, message="已启动全量登录态检测，稍后通过 /api/auth/status 查看结果")


# ═══════════════════════ Token 检查 ═══════════════════════

@app.route("/api/token/check", methods=["GET"])
def token_check():
    user_id, err = _require_auth()
    if err:
        return err
    has = token_manager.has_lingxing_token(user_id)
    return _json(True, has_token=has, user_id=user_id,
                 message="Token已设置" if has else "Token未设置")


# ═══════════════════════ 核心代理 ═══════════════════════

@app.route("/api/proxy", methods=["POST"])
def api_proxy():
    user_id, err = _require_auth()
    if err:
        return err
    request_started = time.time()
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    # 指定领星账号（用户名）直连调用：用该账号全局登录态，无需绑定/切换
    account = (data.get("account") or "").strip()
    # 支持从接口库选择：api_id 或 api_name（与 url 二选一，url 优先）
    lib_api_obj = None
    if not url:
        from modules import api_library
        try:
            if data.get("api_id"):
                lib_api_obj = api_library.get_api(data["api_id"])
            elif data.get("api_name"):
                lib_api_obj = api_library.get_api_by_name(data["api_name"])
            else:
                return _json(False, error="invalid_params", message="请提供 url 或 api_id/api_name")
            url = lib_api_obj["url"]
            data.setdefault("method", lib_api_obj.get("method", "POST"))
            # 接口库默认参数作为 base，用户 body 覆盖
            if lib_api_obj.get("params"):
                merged = dict(lib_api_obj["params"])
                merged.update(data.get("body") or {})
                data["body"] = merged
        except ValueError as e:
            return _json(False, error="api_not_found", message=str(e))
    if not url:
        return _json(False, error="invalid_params", message="请提供 url")
    body = data.get("body") or {}
    auto_pagination = bool(data.get("auto_pagination", False))
    method = data.get("method", "POST")
    if not url.startswith(("http://", "https://")):
        return _json(False, error="invalid_params", message="url 必须以 http:// 或 https:// 开头")

    task, cancel_event = task_manager.create_task(user_id, "proxy", {
        "url": url,
        "method": method,
        "account": account,
        "body": body,
        "auto_pagination": auto_pagination,
        "api_id": (lib_api_obj or {}).get("id", ""),
        "api_name": (lib_api_obj or {}).get("name", ""),
        "kind": (lib_api_obj or {}).get("kind", "web"),
    })
    task_id = task["task_id"]
    task_manager.start_task(task_id)

    def task_progress(message, level="info"):
        task_manager.add_event(task_id, message, level=level)

    try:
        # MCP 工具走 JSON-RPC / streamable-http 通道（仅支持从接口库选择）
        if lib_api_obj is not None and lib_api_obj.get("kind") == "mcp":
            result = proxy_engine.mcp_call(
                user_id, lib_api_obj, body, account=account,
                cancel_event=cancel_event, progress=task_progress,
            )
        else:
            result = proxy_engine.call_api(
                user_id, url, body,
                auto_pagination=auto_pagination, method=method,
                account=account, cancel_event=cancel_event,
                progress=task_progress,
            )
    except Exception as e:
        logger.exception(f"代理任务 {task_id} 执行异常")
        result = {"success": False, "error": "internal_error", "message": str(e)}
    result.setdefault("duration", round(time.time() - request_started, 3))

    if result.get("error") == "task_cancelled":
        task_manager.finish_task(task_id, "cancelled", result, "任务已被主动终止")
        code = 499
    elif result.get("success"):
        task_manager.finish_task(task_id, "succeeded", result, "任务执行成功")
        code = 200
    else:
        task_manager.finish_task(task_id, "failed", result, result.get("message", "任务执行失败"))
        code = 400

    if result.get("_data_file"):
        return _stream_spooled_result(result, task_id, code)

    return _json(
        result.get("success", False),
        task_id=task_id,
        **{k: v for k, v in result.items() if k != "success"},
    ), code


@app.route("/api/proxy/batch", methods=["POST"])
def api_proxy_batch():
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    apis = data.get("apis") or []
    if not isinstance(apis, list) or not apis:
        return _json(False, error="invalid_params", message="请提供 apis 数组")

    task, cancel_event = task_manager.create_task(user_id, "proxy_batch", {
        "api_count": len(apis),
        "apis": apis,
    })
    task_id = task["task_id"]
    task_manager.start_task(task_id)

    def task_progress(message, level="info"):
        task_manager.add_event(task_id, message, level=level)

    results = []
    for item in apis:
        if cancel_event.is_set():
            break
        url = (item.get("url") or "").strip()
        body = item.get("body") or {}
        auto_pagination = bool(item.get("auto_pagination", False))
        if not url:
            results.append({"url": "", "result": {"success": False, "error": "invalid_params", "message": "缺少 url"}})
            continue
        try:
            r = proxy_engine.call_api(user_id, url, body, auto_pagination=auto_pagination,
                                      method=item.get("method", "POST"),
                                      cancel_event=cancel_event,
                                      progress=task_progress)
            spool_path = r.pop("_data_file", None)
            if spool_path:
                r["data_omitted"] = True
                r["data_size"] = r.pop("_data_size", None)
                r["data"] = None
                try:
                    os.unlink(spool_path)
                except OSError:
                    pass
        except Exception as e:
            r = {"success": False, "error": "internal_error", "message": str(e)}
        results.append({"url": url, "result": r})
        if r.get("error") == "task_cancelled":
            break

    success_count = sum(1 for x in results if x["result"].get("success"))
    cancelled = cancel_event.is_set() or any(
        x["result"].get("error") == "task_cancelled" for x in results
    )
    message = ("任务已被主动终止" if cancelled else
               f"完成 {len(results)} 个请求，成功 {success_count} 个")
    task_manager.finish_task(
        task_id,
        "cancelled" if cancelled else ("succeeded" if success_count == len(results) else "failed"),
        {"success": not cancelled and success_count == len(results),
         "total": len(results), "message": message},
        message,
    )
    return _json(
        True,
        task_id=task_id,
        results=results,
        total=len(results),
        success_count=success_count,
        cancelled=cancelled,
        message=message,
    ), 499 if cancelled else 200


# ═══════════════════════ 任务中心 ═══════════════════════

@app.route("/api/tasks", methods=["GET"])
def api_tasks():
    user_id, err = _require_auth()
    if err:
        return err
    limit = min(max(int(request.args.get("limit", 100)), 1), 300)
    tasks = task_manager.list_tasks(limit)
    return _json(True, user_id=user_id, tasks=tasks, count=len(tasks))


@app.route("/api/tasks/<task_id>", methods=["GET"])
def api_task_detail(task_id):
    user_id, err = _require_auth()
    if err:
        return err
    task = task_manager.get_task(task_id)
    if not task:
        return _json(False, error="not_found", message="任务不存在或已过期"), 404
    return _json(True, user_id=user_id, task=task)


@app.route("/api/tasks/<task_id>/cancel", methods=["POST"])
def api_task_cancel(task_id):
    user_id, err = _require_auth()
    if err:
        return err
    result = task_manager.cancel_task(task_id)
    if result.get("ok"):
        return _json(True, user_id=user_id, **result), 202
    if result.get("code") == "not_found":
        return _json(False, user_id=user_id, **result), 404
    return _json(False, user_id=user_id, **result), 409


# ═══════════════════════ 运行日志 ═══════════════════════

@app.route("/api/system/logs", methods=["GET"])
def api_runtime_logs():
    user_id, err = _require_auth()
    if err:
        return err
    try:
        lines = min(max(int(request.args.get("lines", 300)), 20), 3000)
    except ValueError:
        lines = 300
    if not os.path.isfile(RUNTIME_LOG_FILE):
        return _json(
            True, user_id=user_id, lines=[], log_file=RUNTIME_LOG_FILE,
            message="运行日志文件尚未生成",
        )
    try:
        with open(RUNTIME_LOG_FILE, "r", encoding="utf-8", errors="replace") as handle:
            content = handle.readlines()
        content = [_ANSI_ESCAPE_RE.sub("", line) for line in content]
        stat = os.stat(RUNTIME_LOG_FILE)
        return _json(
            True,
            user_id=user_id,
            log_file=RUNTIME_LOG_FILE,
            lines=content[-lines:],
            size=stat.st_size,
            modified_at=time.strftime(
                "%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_mtime)
            ),
        )
    except Exception as e:
        logger.exception("读取运行日志失败")
        return _json(False, error="log_read_failed", message=str(e))


# ═══════════════════════ 配额与日志 ═══════════════════════

@app.route("/api/quota", methods=["GET"])
def api_quota():
    user_id, err = _require_auth()
    if err:
        return err
    return _json(True, user_id=user_id, quota=quota_manager.get_quota_info(user_id))


@app.route("/api/logs", methods=["GET"])
def api_logs():
    """调用日志查询（时间倒序 + 分页 + 筛选）

    查询参数：
      scope=self|all   统计范围（all=聚合所有用户，默认 self）
      user=<user_id>   指定用户（scope=self 时默认当前登录用户；user=* 等同 scope=all）
      status=all|success|fail
      start=YYYY-MM-DD  起始日期（含）
      end=YYYY-MM-DD    结束日期（含）
      keyword=xxx       URL / 错误信息模糊匹配
      tz=n              调用方时区相对 UTC 的偏移（分钟，默认 0=服务器时区），用于日期筛选
      page / page_size 分页（提供任一时按分页返回，page_size 支持 20/30/50/100/200）
      limit=n          兼容旧调用（无 page/page_size 时生效）
    """
    user_id, err = _require_auth()
    if err:
        return err

    args = request.args
    scope = (args.get("scope") or "self").strip().lower()
    target_user = (args.get("user") or "").strip()
    status = (args.get("status") or "all").strip().lower()
    start_date = (args.get("start") or "").strip()
    end_date = (args.get("end") or "").strip()
    keyword = (args.get("keyword") or "").strip()
    try:
        tz_offset = int(float(args.get("tz", 0)))
    except (TypeError, ValueError):
        tz_offset = 0
    tz_offset = max(-1440, min(tz_offset, 1440))

    # 筛选优先级：指定具体用户 > 全部用户(scope=all / user=*) > 当前登录用户
    if target_user and target_user != "*":
        all_users = False
        query_user = target_user
    else:
        all_users = scope == "all" or target_user == "*"
        query_user = None if all_users else user_id
    if status not in ("success", "fail"):
        status = None

    try:
        logs = log_manager.query_logs(user_id=query_user, all_users=all_users,
                                      status=status, start_date=start_date,
                                      end_date=end_date, keyword=keyword,
                                      tz_offset_minutes=tz_offset)
    except Exception as e:
        logger.error(f"查询调用日志失败: {e}")
        return _json(False, error="query_failed", message=f"查询日志失败: {e}")

    total = len(logs)
    success_count = sum(1 for x in logs if x.get("success"))
    fail_count = total - success_count
    base = {
        "user_id": user_id,
        "scope": "all" if all_users else "self",
        "filter_user": "" if all_users else query_user,
        "total": total,
        "success_count": success_count,
        "fail_count": fail_count,
        # 服务器时区偏移（分钟）：前端用于换算旧日志（无 ts 字段）的展示时间
        "server_tz_offset": log_manager.server_tz_offset_minutes(),
    }

    if "page" in args or "page_size" in args:
        try:
            page = max(1, int(args.get("page", 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            page_size = int(args.get("page_size", 50))
        except (TypeError, ValueError):
            page_size = 50
        page_size = max(1, min(page_size, 1000))
        pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, pages)
        start_idx = (page - 1) * page_size
        paged = logs[start_idx:start_idx + page_size]
        return _json(True, logs=paged, count=len(paged),
                     page=page, page_size=page_size, pages=pages, **base)

    try:
        limit = min(int(args.get("limit", 50)), 1000)
    except (TypeError, ValueError):
        limit = 50
    return _json(True, logs=logs[:limit], count=min(total, limit), **base)


@app.route("/api/logs/users", methods=["GET"])
def api_logs_users():
    """有调用日志的用户列表（供日志页面「用户」筛选下拉使用）"""
    user_id, err = _require_auth()
    if err:
        return err
    try:
        users = log_manager.list_log_users()
    except Exception as e:
        logger.error(f"获取日志用户列表失败: {e}")
        return _json(False, error="query_failed", message=str(e))
    # 注册用户信息（company_id 等）用于展示更友好的标签
    try:
        name_map = {u["user_id"]: u for u in user_manager.list_users()}
    except Exception:
        name_map = {}
    items = [{
        "user_id": uid,
        "company_id": (name_map.get(uid) or {}).get("company_id", ""),
        "registered": uid in name_map,
    } for uid in users]
    return _json(True, user_id=user_id, users=items, count=len(items))


# ═══════════════════════ 数据仓库 ═══════════════════════

@app.route("/api/data/tables", methods=["GET"])
def api_data_tables():
    """列出数据表和基础统计（兼容旧 tables 字段）。"""
    user_id, err = _require_auth()
    if err:
        return err
    from modules import data_store
    datasets = data_store.list_datasets()
    return _json(
        True,
        user_id=user_id,
        datasets=datasets,
        tables=[x["table"] for x in datasets],
        count=len(datasets),
    )


@app.route("/api/data/overview", methods=["GET"])
def api_data_overview():
    user_id, err = _require_auth()
    if err:
        return err
    from modules import data_store
    datasets = data_store.list_datasets()
    return _json(
        True,
        user_id=user_id,
        datasets=datasets,
        count=len(datasets),
        total_records=sum(int(x.get("records") or 0) for x in datasets),
    )


def _data_filters_from_args(args):
    return {
        "status": args.get("status", "all"),
        "url": args.get("url", ""),
        "keyword": args.get("keyword", args.get("q", "")),
        "start": args.get("start", ""),
        "end": args.get("end", ""),
    }


@app.route("/api/data/query", methods=["GET"])
def api_data_query():
    """分页查询入库数据，支持接口、状态、日期和全文关键字筛选。"""
    user_id, err = _require_auth()
    if err:
        return err
    account = request.args.get("account", "")
    if not account:
        return _json(False, error="invalid_params", message="请提供 account 参数（领星账号后缀）")
    from modules import data_store
    try:
        page = max(1, int(request.args.get("page", 1)))
        page_size = max(1, min(int(request.args.get("page_size", 20)), 200))
    except (TypeError, ValueError):
        page, page_size = 1, 20
    result = data_store.query_data_page(
        account,
        page=page,
        page_size=page_size,
        filters=_data_filters_from_args(request.args),
    )
    rows = result.get("rows") or []
    return _json(
        True,
        user_id=user_id,
        account=account,
        rows=rows,
        data=rows,
        count=len(rows),
        total=result.get("total", 0),
        page=result.get("page", 1),
        page_size=result.get("page_size", page_size),
        pages=result.get("pages", 1),
        error=result.get("error", ""),
    )


@app.route("/api/data/record", methods=["GET"])
def api_data_record():
    user_id, err = _require_auth()
    if err:
        return err
    account = (request.args.get("account") or "").strip()
    record_id = (request.args.get("id") or "").strip()
    if not account or not record_id:
        return _json(False, error="invalid_params", message="请提供 account 和 id")
    from modules import data_store
    try:
        record = data_store.get_record(account, int(record_id))
    except (TypeError, ValueError):
        return _json(False, error="invalid_params", message="id 必须是数字")
    if not record:
        return _json(False, error="not_found", message="数据记录不存在"), 404
    return _json(True, user_id=user_id, account=account, record=record)


@app.route("/api/data/stats", methods=["GET"])
def api_data_stats():
    user_id, err = _require_auth()
    if err:
        return err
    account = (request.args.get("account") or "").strip()
    if not account:
        return _json(False, error="invalid_params", message="请提供 account")
    from modules import data_store
    stats = data_store.get_dataset_stats(
        account, filters=_data_filters_from_args(request.args)
    )
    return _json(True, user_id=user_id, account=account, **stats)


@app.route("/api/data/fields", methods=["GET"])
def api_data_fields():
    user_id, err = _require_auth()
    if err:
        return err
    account = (request.args.get("account") or "").strip()
    if not account:
        return _json(False, error="invalid_params", message="请提供 account")
    try:
        sample = int(request.args.get("sample", 500))
    except ValueError:
        sample = 500
    from modules import data_store
    result = data_store.analyze_fields(
        account, sample_archives=sample,
        filters=_data_filters_from_args(request.args),
    )
    return _json(True, user_id=user_id, account=account, **result)


@app.route("/api/data/export", methods=["GET"])
def api_data_export():
    user_id, err = _require_auth()
    if err:
        return err
    account = (request.args.get("account") or "").strip()
    if not account:
        return _json(False, error="invalid_params", message="请提供 account")
    export_format = (request.args.get("format") or "json").lower()
    if export_format not in ("json", "csv"):
        return _json(False, error="invalid_params", message="format 仅支持 json 或 csv")
    try:
        limit = int(request.args.get("limit", 10000))
    except ValueError:
        limit = 10000
    from modules import data_store
    import json
    rows = data_store.export_records(
        account,
        filters=_data_filters_from_args(request.args),
        limit=limit,
    )
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe_account = data_store.normalize_account_suffix(account)
    if export_format == "csv":
        import csv
        import io
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=["id", "fetch_time", "api_url", "body", "total", "data", "status", "extra"],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(row.get(key), ensure_ascii=False)
                if isinstance(row.get(key), (dict, list)) else row.get(key)
                for key in writer.fieldnames
            })
        return Response(
            "\ufeff" + buffer.getvalue(),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="lx_data_{safe_account}_{stamp}.csv"'
            },
        )
    return Response(
        json.dumps(rows, ensure_ascii=False, indent=2),
        content_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="lx_data_{safe_account}_{stamp}.json"'
        },
    )


# ═══════════════════════ 浏览器端口管理（按领星账号独立 CDP） ═══════════════════════

@app.route("/api/browser/status", methods=["GET"])
def browser_status():
    """所有账号浏览器状态（端口/在线/启动时间）"""
    user_id, err = _require_auth()
    if err:
        return err
    from modules import account_browser
    return _json(True, user_id=user_id, **account_browser.browser_status_fast())


@app.route("/api/browser/release", methods=["POST"])
def browser_release():
    """释放账号浏览器端口：{"account_key": "lx_account:xxx"} 或 {"username": "领星账号"}"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    acct_key = (data.get("account_key") or "").strip()
    if not acct_key:
        username = (data.get("username") or "").strip()
        if not username:
            return _json(False, error="invalid_params", message="请提供 account_key 或 username")
        acct_key = f"lx_account:{username}"
    from modules import account_browser
    account_browser.release_browser(acct_key)
    return _json(True, message=f"浏览器端口已释放: {acct_key}")


@app.route("/api/browser/restart", methods=["POST"])
def browser_restart():
    """重建账号浏览器（端口异常时用）：{"account_key"} 或 {"username"}"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    acct_key = (data.get("account_key") or "").strip()
    if not acct_key:
        username = (data.get("username") or "").strip()
        if not username:
            return _json(False, error="invalid_params", message="请提供 account_key 或 username")
        acct_key = f"lx_account:{username}"
    from modules import account_browser
    try:
        entry = account_browser.restart_browser(acct_key)
        return _json(True, message=f"浏览器已重建: {acct_key}",
                     port=entry["port"], account_key=acct_key)
    except Exception as e:
        return _json(False, error="restart_failed", message=str(e))


@app.route("/api/browser/open", methods=["POST"])
def browser_open_visible():
    """显式打开领星账号的可见浏览器，供人工完成 MFA 或检查页面。"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    if not username:
        return _json(False, error="invalid_params", message="请提供领星 username")
    target_url = (data.get("url") or "").strip()
    if target_url and not target_url.startswith(("http://", "https://")):
        return _json(False, error="invalid_params", message="url 必须以 http:// 或 https:// 开头")
    from modules import account_browser
    try:
        entry = account_browser.open_visible_browser(
            f"lx_account:{username}", target_url or config.LX_LISTING_URL
        )
        remote_url = ""
        if config.VNC_ENABLED:
            host = request.host.split(":", 1)[0]
            remote_url = (
                f"{request.scheme}://{host}:{config.VNC_PORT}"
                "/vnc.html?autoconnect=1&resize=scale&reconnect=1"
            )
        return _json(
            True,
            message=(
                "远程浏览器已打开，请通过 noVNC 完成登录或 MFA 验证"
                if remote_url else
                "可见浏览器已打开，请在服务器桌面完成登录或 MFA 验证"
            ),
            remote_url=remote_url,
            **entry,
        )
    except Exception as e:
        logger.exception(f"打开账号 {username} 可见浏览器失败")
        return _json(False, error="browser_open_failed", message=str(e))


@app.route("/api/browser/capture", methods=["POST"])
def browser_capture_login_state():
    """在人工登录/MFA 完成后，从该账号浏览器重新捕获并保存登录态。"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    if not username:
        return _json(False, error="invalid_params", message="请提供领星 username")
    from modules import browser_auth
    try:
        state = browser_auth.capture_account_token(username)
        if not state or not state.get("token"):
            return _json(
                False,
                error="capture_failed",
                message="尚未捕获到有效登录态，请确认浏览器已完成登录后重试",
            )
        safe_state = {k: v for k, v in state.items() if k != "token"}
        return _json(
            True,
            message="领星登录态已重新捕获并保存",
            has_token=True,
            **safe_state,
        )
    except Exception as e:
        logger.exception(f"捕获账号 {username} 登录态失败")
        return _json(False, error="capture_failed", message=str(e))


@app.route("/api/auth/mfa/<username>", methods=["GET"])
def api_get_mfa(username):
    user_id, err = _require_auth()
    if err:
        return err
    from modules import browser_auth
    return _json(True, user_id=user_id, username=username,
                 **browser_auth.get_mfa_status(username))


@app.route("/api/auth/mfa/<username>", methods=["POST"])
def api_save_mfa(username):
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    secret = (data.get("secret") or "").strip()
    algorithm = str(data.get("algorithm") or "SHA1").strip().upper()
    if not secret:
        return _json(False, error="invalid_params", message="请提供身份验证器 Secret")
    from modules import browser_auth
    try:
        # Validate base32 / algorithm before persisting.
        browser_auth._generate_totp(secret, algorithm)
        browser_auth.save_mfa_secret(username, secret, algorithm)
        return _json(True, user_id=user_id, message="TOTP 配置已保存",
                     username=username, **browser_auth.get_mfa_status(username))
    except Exception as e:
        return _json(False, error="invalid_mfa_secret", message=str(e))


@app.route("/api/auth/mfa/<username>", methods=["DELETE"])
def api_delete_mfa(username):
    user_id, err = _require_auth()
    if err:
        return err
    from modules import browser_auth
    browser_auth.clear_mfa_secret(username)
    return _json(True, user_id=user_id, message="TOTP 配置已清除", username=username)


# ═══════════════════════ API 接口库 ═══════════════════════

@app.route("/api/api-lib/list", methods=["GET"])
def api_lib_list():
    user_id, err = _require_auth()
    if err:
        return err
    from modules import api_library
    apis = api_library.list_apis()
    return _json(True, user_id=user_id, apis=apis, count=len(apis))


@app.route("/api/api-lib/add", methods=["POST"])
def api_lib_add():
    """添加接口到库：{name, url, method, params, description}"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    from modules import api_library
    try:
        api = api_library.add_api(
            name=data.get("name", ""),
            url=data.get("url", ""),
            method=data.get("method", "POST"),
            params=data.get("params") or {},
            description=data.get("description", ""),
            nav_note=data.get("nav_note", ""),
            source=data.get("source", "manual"),
            kind=data.get("kind", "web"),
            meta=data.get("meta") or {},
        )
        return _json(True, message="接口已添加", **api)
    except ValueError as e:
        return _json(False, error="add_failed", message=str(e))


@app.route("/api/api-lib/update", methods=["POST"])
def api_lib_update():
    """更新接口：{api_id, name?, url?, method?, params?, description?}"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    api_id = (data.get("api_id") or "").strip()
    if not api_id:
        return _json(False, error="invalid_params", message="请提供 api_id")
    from modules import api_library
    try:
        api = api_library.update_api(
            api_id,
            name=data.get("name"),
            url=data.get("url"),
            method=data.get("method"),
            params=data.get("params"),
            description=data.get("description"),
            nav_note=data.get("nav_note"),
            kind=data.get("kind"),
            meta=data.get("meta"),
        )
        return _json(True, message="接口已更新", **api)
    except ValueError as e:
        return _json(False, error="update_failed", message=str(e))


@app.route("/api/api-lib/delete", methods=["POST"])
def api_lib_delete():
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    api_id = (data.get("api_id") or "").strip()
    if not api_id:
        return _json(False, error="invalid_params", message="请提供 api_id")
    from modules import api_library
    api_library.delete_api(api_id)
    return _json(True, message=f"接口 {api_id} 已删除")


@app.route("/api/api-lib/export", methods=["GET"])
def api_lib_export():
    """导出接口库（JSON 数组，可用于批量导入/备份）"""
    user_id, err = _require_auth()
    if err:
        return err
    from modules import api_library
    apis = api_library.list_apis()
    return _json(True, user_id=user_id,
                 exported_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                 count=len(apis), apis=apis)


@app.route("/api/api-lib/import", methods=["POST"])
def api_lib_import():
    """批量导入接口：{apis: [...]} 或 {items: [...]}

    同名+同 URL 视为更新（保留原 id），其余新增；单条失败不影响其他条目。
    """
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    items = data.get("apis") or data.get("items") or []
    if not isinstance(items, list) or not items:
        return _json(False, error="invalid_params", message="请提供 apis 数组")

    from modules import api_library
    existing = {(a.get("name"), a.get("url")) for a in api_library.list_apis()}
    imported = updated = failed = 0
    results = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            failed += 1
            results.append({"index": idx, "ok": False, "message": "条目不是对象"})
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if not name or not url:
            failed += 1
            results.append({"index": idx, "ok": False, "name": name,
                            "message": "name 和 url 必填"})
            continue
        try:
            api = api_library.add_api(
                name=name, url=url,
                method=item.get("method", "POST"),
                params=item.get("params") if isinstance(item.get("params"), dict) else {},
                description=item.get("description", ""),
                nav_note=item.get("nav_note", ""),
                source=str(item.get("source") or "manual"),
                kind=str(item.get("kind") or "web"),
                meta=item.get("meta") if isinstance(item.get("meta"), dict) else {},
            )
            is_update = (name, url) in existing
            if is_update:
                updated += 1
            else:
                imported += 1
            results.append({"index": idx, "ok": True, "id": api.get("id"),
                            "name": api.get("name"), "url": api.get("url"),
                            "updated": is_update})
        except Exception as e:
            failed += 1
            results.append({"index": idx, "ok": False, "name": name,
                            "message": str(e)[:200]})
    return _json(True, message=f"导入完成：新增 {imported}，更新 {updated}，失败 {failed}",
                 imported=imported, updated=updated, failed=failed,
                 results=results, total=len(items))


# ═══════════════════════ DeepSeek AI 接口解析 ═══════════════════════

@app.route("/api/ai/parse", methods=["POST"])
def ai_parse():
    """DeepSeek 解析领星接口：{text, trial?} 返回接口定义；trial=true 时自动试调一次

    试调（不占配额/不记日志）通过后前端才允许保存到接口库，
    避免解析出的参数不对导致接入失败或返回空数据。
    """
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    account = (data.get("account") or "").strip()
    if not text:
        return _json(False, error="invalid_params", message="请输入领星接口信息（URL/文档/说明）")
    if data.get("trial") and not account:
        from modules import token_manager
        if not token_manager.has_lingxing_token(user_id):
            return _json(
                False,
                error="test_account_required",
                message="请先选择用于试调的领星账号",
            )
    from modules import deepseek_ai
    try:
        parsed = deepseek_ai.ai_parse(text)
        resp = dict(parsed)
        if data.get("trial"):
            from modules import proxy_engine
            trial = proxy_engine.trial_call(
                user_id, parsed["url"], parsed.get("params") or {},
                method=parsed.get("method", "POST"), account=account)
            trial_data = trial.get("data") or []
            trial_sample = (
                trial_data[:3] if isinstance(trial_data, list)
                else trial_data if isinstance(trial_data, dict)
                else trial_data
            )
            try:
                import json as _sample_json
                sample_text = _sample_json.dumps(trial_sample, ensure_ascii=False)
                if len(sample_text) > 6000:
                    trial_sample = {
                        "truncated": True,
                        "preview": sample_text[:6000],
                    }
            except Exception:
                trial_sample = str(trial_sample)[:6000]
            resp["trial"] = {
                "run": True,
                "success": trial.get("success", False),
                "total": trial.get("total"),
                "returned": len(trial_data) if isinstance(trial_data, list) else "-",
                "message": trial.get("message", ""),
                "sample": trial_sample,
            }
        return _json(True, message="AI 解析完成", **resp)
    except Exception as e:
        logger.error(f"AI 解析失败: {e}")
        return _json(False, error="ai_parse_failed", message=str(e))


@app.route("/api/ai/trial", methods=["POST"])
def ai_trial():
    """试调接口定义（不占配额/不记日志/不入库）：{url, method, body, account?}"""
    user_id, err = _require_auth()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    body = data.get("body") or {}
    method = data.get("method", "POST")
    account = (data.get("account") or "").strip()
    if not url:
        return _json(False, error="invalid_params", message="请提供 url")
    if not url.startswith(("http://", "https://")):
        return _json(False, error="invalid_params", message="url 必须以 http:// 或 https:// 开头")
    if not account:
        from modules import token_manager
        if not token_manager.has_lingxing_token(user_id):
            return _json(
                False,
                error="test_account_required",
                message="请先选择用于试调的领星账号",
            ), 400
    from modules import proxy_engine
    result = proxy_engine.trial_call(user_id, url, body, method=method, account=account)
    code = 200 if result.get("success") else 400
    return _json(result.get("success"),
                 **{k: v for k, v in result.items() if k != "success"}), code


if __name__ == "__main__":
    removed_spools = proxy_engine.cleanup_spool_files()
    if removed_spools:
        logger.warning(f"已清理 {removed_spools} 个上次进程遗留的分页临时文件")
    interrupted = task_manager.mark_interrupted_tasks()
    if interrupted:
        logger.warning(f"已将 {interrupted} 个上次未结束的任务标记为 interrupted")
    # 预置接口库：来自 docs/ 两份需求文档的全部接口（已存在则跳过，不覆盖用户修改）
    from modules import api_library
    api_library.seed_default_apis()
    # 预置系统账号：自动补货系统 / 采购品名同步系统（已存在则跳过）
    from modules import user_manager
    user_manager.seed_system_users()

    from modules import login_watchdog
    from modules import data_maintenance
    # Flask debug 重载器会启动双进程，只在真正的工作进程中启动看门狗
    if not config.DEBUG or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        login_watchdog.start()
        data_maintenance.start()
    logger.info(f"启动领星API代理服务: {config.HOST}:{config.PORT} (debug={config.DEBUG})")
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, threaded=True)
