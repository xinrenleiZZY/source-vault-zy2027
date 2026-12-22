# -*- coding: utf-8 -*-
"""
多用户浏览器登录态管理（CDP 接入浏览器，自动登录 + 捕获登录态）

设计要点（多用户隔离核心）：
  - 单次连接：服务内只维护一条 CDP 连接，全局复用，避免反复启动/停止 Playwright
  - 上下文池：每个用户一个独立 browser context（cookie/存储完全隔离），互不干扰
  - 全局锁：Playwright sync API 非线程安全，所有浏览器操作通过全局锁串行执行
    （登录属于低频操作——每人首次/刷新一次，串行不会造成实际堵塞）
  - 捕获字段：auth-token + x-ak-company-id + x-ak-uid 三个关键登录态，
    按用户写入 Redis，供代理引擎动态注入请求头
  - 凭证留存：首次登录的用户账号密码加密存储，token 过期时自动重登刷新

使用：
    from modules import browser_auth
    browser_auth.auto_login(user_id, username, password)
    browser_auth.refresh_token(user_id)          # 8003 时自动调用
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import struct
import sys
import threading
import time
import uuid
from typing import Optional

from . import config, storage

logger = logging.getLogger(__name__)

# 前端未登录时会发出 auth-token: null / undefined 之类的占位值，
# 必须当成"没拿到 token"，否则会把废值写进账号库并导致永远刷新失败
_INVALID_TOKEN_LITERALS = {"null", "undefined", "none", "nan", "false", "0", ""}


def _is_valid_token(val) -> bool:
    """领星 auth-token 基本合法性校验（长度 + 排除空值字面量）"""
    if not isinstance(val, str):
        return False
    s = val.strip()
    return len(s) > 20 and s.lower() not in _INVALID_TOKEN_LITERALS

# 登录页元素定位（CSS 选择器，对应网页前端结构）
LOGIN_URL = config.LX_LOGIN_URL
LISTING_URL = config.LX_LISTING_URL
SELECTORS = {
    "username_input": "#app > div > div.center > div > div.right-container > div.loginForm > form > div:nth-child(1) > div > div > input",
    "username_input_fb": 'input[placeholder="手机号/用户名/邮箱"]',
    "password_input": "#app > div > div.center > div > div.right-container > div.loginForm > form > div.el-form-item.is-success.is-required.el-form-item--large.last-form-item > div > div > input",
    "password_input_fb": 'input[placeholder="密码"]',
    "login_btn": "#app > div > div.center > div > div.right-container > div.loginForm > form > div.el-form-item.login-item.el-form-item--large > div > button",
    "login_btn_fb": 'button:has-text("登录")',
    "account_tab": 'text="账号登录"',
}

# 登录态凭证的 Redis Key
_CRED_KEY = "lx:cred:{user_id}"
_MFA_KEY = "lx:mfa:{username}"
_TOTP_ALGORITHMS = {
    "SHA1": hashlib.sha1,
    "SHA256": hashlib.sha256,
    "SHA512": hashlib.sha512,
}

_browser = None
_pw = None
_contexts = {}
_context_owner = {}  # context key -> 归属领星用户名（用于判断 context 对应哪个账号）
_browser_lock = threading.RLock()
_capture_cache = {}


# ═══════════════════════ 通用弹窗处理系统 ═══════════════════════
# 登录过程中可能弹出各种提示窗（MFA 引导、二次认证、公告、升级提醒等）。
# 每条规则 = 按钮选择器 + 按钮文本关键词（命中任一即点击）。
# 系统在登录等待循环中自动扫描，匹配到可见弹窗按钮就处理。
# 如需支持新弹窗：在此注册一条规则即可（或扩展"通用弹窗"兜底选择器）。

POPUP_RULES = [
    # ── MFA 设备设置弹窗（登录后引导设置 MFA 设备，共两个按钮，间隔 1.5 秒依次点击） ──
    {"name": "MFA设备_我知道了", "selector": "#reset-password > div.content > div.ak-text-center > button", "texts": ["我知道了"], "interval": 1.5},
    {"name": "二次认证_完成登录", "selector": "#reset-password > div.content > button", "texts": ["完成登录"], "interval": 1.5},
    {"name": "二次认证_跳过", "selector": "#reset-password button", "texts": ["跳过"], "interval": 1.5},
    # ── 绑定手机号页（bindMobile，登录后引导绑定手机号，点「跳过，暂不绑定」） ──
    {"name": "绑定手机_跳过", "selector": "span.el-tooltip:has-text('跳过，暂不绑定')", "texts": [], "interval": 1.5},
    {"name": "绑定手机_跳过2", "selector": "button:has-text('跳过，暂不绑定')", "texts": [], "interval": 1.5},
    # ── 通用弹窗兜底（Element UI 弹窗容器 + 常用按钮文本） ──
    {"name": "通用_我知道了", "selector": ".el-dialog button", "texts": ["我知道了", "知道了"]},
    {"name": "通用_跳过/暂不", "selector": ".el-dialog button", "texts": ["跳过", "暂不", "以后再说", "稍后"]},
    {"name": "通用_确认", "selector": ".el-dialog button", "texts": ["确认", "确定", "好的", "OK"]},
    {"name": "通用_关闭", "selector": ".el-dialog__headerbtn", "texts": [""]},  # 关闭按钮（无文本）
]


def _scan_and_handle_popups(page) -> bool:
    """扫描全部弹窗规则，匹配到可见按钮则点击。

    对每条规则遍历其选择器命中的所有元素，逐个校验可见性与文本，
    命中即点击（避免 .first 点错按钮）。点击后按规则 interval 等待
    （MFA 设备弹窗等需间隔 1.5 秒再点下一个按钮）。

    Returns:
        True=已处理某个弹窗（调用方应继续等待/扫描），False=无匹配弹窗
    """
    for rule in POPUP_RULES:
        try:
            loc = page.locator(rule["selector"])
            count = loc.count()
            for i in range(count):
                btn = loc.nth(i)
                if not btn.is_visible():
                    continue
                text = (btn.inner_text() or "").strip()
                if rule["texts"] and not any(t in text for t in rule["texts"]):
                    continue
                btn.click()
                logger.info(f"[弹窗系统] 已处理: {rule['name']} (text={text!r})")
                time.sleep(rule.get("interval", 0))
                return True
        except Exception:
            continue
    _report_unmatched_popups(page)
    return False


_unmatched_popup_seen = set()


def _report_unmatched_popups(page) -> None:
    """扫描未被规则匹配的可见弹窗并上报（供补充到「登录验证库」）。

    每次登录中遇到库外新弹窗，这里会把弹窗内容与按钮文本打出来，
    便于人工确认后把新规则加进 POPUP_RULES。
    """
    try:
        for sel in (".el-dialog", ".el-message-box"):
            loc = page.locator(sel)
            for i in range(loc.count()):
                try:
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    text = (el.inner_text() or "").strip()
                    if not text:
                        continue
                    key = hashlib.md5(text.encode("utf-8")).hexdigest()[:12]
                    if key in _unmatched_popup_seen:
                        continue
                    btns = []
                    b_loc = el.locator("button")
                    for j in range(b_loc.count()):
                        try:
                            b = b_loc.nth(j)
                            if b.is_visible():
                                btns.append((b.inner_text() or "").strip()[:30])
                        except Exception:
                            pass
                    _unmatched_popup_seen.add(key)
                    logger.warning(f"[登录验证库] 发现未匹配弹窗: 内容={text[:160]!r} 按钮={btns}")
                except Exception:
                    continue
    except Exception:
        pass


# ═══════════════════════ 浏览器连接（单例 + 自动重连） ═══════════════════════

def _get_account_key(user_id: str) -> str:
    """解析用户绑定的领星账号标识（隔离维度 = 领星账号，而非代理用户）。

    同一领星账号的多个代理用户共享同一个浏览器 context：
      1. 优先用领星登录用户名（同公司多账号 company_id 相同会冲突）
      2. 缺失时用领星 company_id
      3. 兜底用代理用户 id
    """
    from . import token_manager
    cred = get_credentials(user_id)
    if cred and cred.get("username"):
        return f"lx_account:{cred['username']}"
    identity = token_manager.get_user_identity(user_id)
    company_id = (identity or {}).get("company_id", "")
    if company_id:
        return f"lx_account:{company_id}"
    return f"lx_account:{user_id}"


def _resolve_cdp_url() -> str:
    """构造 CDP 连接 URL：主机名解析为 IP。

    Chrome 111+ 的 CDP 校验 Host 头，仅接受 IP 或 localhost；
    Docker 内服务名（如 browser）会被拒绝(500)。解析为 IP 后绕过。
    """
    import socket
    host = config.LX_CDP_HOST
    try:
        if not host.replace(".", "").isdigit():  # 非 IP → 解析
            host = socket.gethostbyname(host)
    except Exception:
        pass
    return f"http://{host}:{config.LX_CDP_PORT}"


def _ensure_browser():
    """兼容入口：默认浏览器连接（新架构下不再使用，保留防外部调用报错）。

    新架构：每个领星账号一个独立浏览器实例 + 独立 CDP 端口，
    由 account_browser 模块管理。此函数仅为旧接口兼容。
    """
    from . import account_browser
    return account_browser.ensure_browser("lx_default")["browser"]


def _get_context_for_login(user_id: str, username: str):
    """登录专用：获取「目标领星账号」的独立浏览器 context（每个账号一个浏览器）。

    按领星账号 username 隔离——每个账号启动独立 Chromium（独立 CDP 端口），
    登录/刷新都在该账号自己的浏览器里进行，互不干扰；同一账号多用户共享。
    返回 (ctx, account_key)。
    """
    from . import account_browser
    account_key = f"lx_account:{username}"
    ctx = account_browser.get_context(account_key)
    return ctx, account_key


def _reset_browser():
    """兼容入口：重置默认浏览器缓存"""
    global _browser, _pw, _contexts, _context_owner
    with _browser_lock:
        try:
            if _pw:
                _pw.stop()
        except Exception:
            pass
        _browser = None
        _pw = None
        _contexts = {}
        _context_owner = {}


def check_browser_health() -> bool:
    """探测浏览器是否可用（供 /health 上报）。

    任一账号的独立浏览器存活即视为浏览器可用。
    """
    try:
        from . import account_browser
        return account_browser.check_browser_health()
    except Exception:
        return False


# ═══════════════════════ 凭证存取 ═══════════════════════

def _obfuscate(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _deobfuscate(text: str) -> str:
    try:
        return base64.b64decode(text.encode("ascii")).decode("utf-8")
    except Exception:
        return text


def save_credentials(user_id: str, username: str, password: str):
    """保存用户领星账号密码（base64 混淆存储，用于自动刷新）"""
    cred = {
        "username": _obfuscate(username),
        "password": _obfuscate(password),
    }
    storage.set_json(_CRED_KEY.format(user_id=user_id), cred)


def _normalize_mfa_secret(secret: str) -> str:
    return "".join((secret or "").upper().split()).replace("-", "")


def _normalize_mfa_algorithm(algorithm: str) -> str:
    normalized = (algorithm or "SHA1").upper().replace("-", "")
    if normalized not in _TOTP_ALGORITHMS:
        raise ValueError(
            f"不支持的 TOTP 算法: {algorithm!r}，可选 SHA1 / SHA256 / SHA512"
        )
    return normalized


def save_mfa_secret(username: str, secret: str, algorithm: str = "SHA1"):
    """保存账号身份验证器密钥，统一写入标准 JSON。"""
    username = (username or "").strip()
    secret = _normalize_mfa_secret(secret)
    algorithm = _normalize_mfa_algorithm(algorithm)
    if not username or not secret:
        return
    storage.set_json(
        _MFA_KEY.format(username=username),
        {"secret": secret, "algorithm": algorithm},
    )


def _get_mfa_config(username: str) -> Optional[dict]:
    """读取 MFA 配置，并兼容历史纯 Secret 格式。"""
    username = (username or "").strip()
    if not username:
        return None
    raw = (storage.get_key(_MFA_KEY.format(username=username)) or "").strip()
    if not raw:
        return None
    if raw.startswith("{"):
        try:
            config = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            logger.warning(f"账号 {username} 的 MFA JSON 配置无法解析")
            return None
        secret = _normalize_mfa_secret(str(config.get("secret", "")))
        try:
            algorithm = _normalize_mfa_algorithm(
                str(config.get("algorithm", "SHA1"))
            )
        except ValueError as e:
            logger.warning(f"账号 {username} 的 MFA 配置无效: {e}")
            return None
    else:
        secret = _normalize_mfa_secret(raw)
        algorithm = "SHA1"
    return {"secret": secret, "algorithm": algorithm} if secret else None


def _get_mfa_secret(username: str) -> str:
    """兼容旧调用，只返回 Secret。"""
    config = _get_mfa_config(username)
    return config["secret"] if config else ""


def get_mfa_status(username: str) -> dict:
    config_value = _get_mfa_config(username)
    if not config_value:
        return {"configured": False, "algorithm": ""}
    return {
        "configured": True,
        "algorithm": config_value.get("algorithm", "SHA1"),
    }


def get_mfa_secret_for_migration(username: str) -> Optional[dict]:
    """Return MFA config for the offline account migration tool."""
    return _get_mfa_config(username)


def clear_mfa_secret(username: str) -> bool:
    storage.delete_key(_MFA_KEY.format(username=(username or "").strip()))
    return True


def _generate_totp(secret: str, algorithm: str = "SHA1") -> str:
    """生成 6 位 TOTP（RFC 6238、30 秒周期）。"""
    secret = _normalize_mfa_secret(secret)
    if not secret:
        return ""
    algorithm = _normalize_mfa_algorithm(algorithm)
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    counter = int(time.time()) // 30
    digest = hmac.new(
        key, struct.pack(">Q", counter), _TOTP_ALGORITHMS[algorithm]
    ).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1000000:06d}"


def migrate_mfa_secrets() -> int:
    """把历史纯 Secret 迁移为统一 JSON；已有合法 JSON 保持不变。"""
    migrated = 0
    for key in storage.scan_keys("lx:mfa:*"):
        username = key.split("lx:mfa:", 1)[-1]
        raw = (storage.get_key(key) or "").strip()
        existing = None
        if raw.startswith("{"):
            config = _get_mfa_config(username)
            try:
                existing = json.loads(raw)
            except (TypeError, json.JSONDecodeError):
                existing = None
        else:
            config = (
                {"secret": _normalize_mfa_secret(raw), "algorithm": "SHA1"}
                if raw
                else None
            )
        if not config:
            continue
        expected = {
            "secret": config["secret"],
            "algorithm": config["algorithm"],
        }
        if existing != expected:
            storage.set_json(key, expected)
            migrated += 1
    logger.info(f"MFA Secret 格式迁移完成，共转换 {migrated} 个 Key")
    return migrated


def get_credentials(user_id: str) -> Optional[dict]:
    cred = storage.get_json(_CRED_KEY.format(user_id=user_id))
    if cred is None:
        return None
    return {
        "username": _deobfuscate(cred.get("username", "")),
        "password": _deobfuscate(cred.get("password", "")),
    }


def clear_credentials(user_id: str):
    storage.delete_key(_CRED_KEY.format(user_id=user_id))


# ═══════════════════════ 登录态捕获 ═══════════════════════

def _capture_login_state(page, wait_seconds: int = 15) -> dict:
    """捕获 auth-token / company_id / uid（多路捕获）。

    捕获源（按可靠性排序，先取到的值生效）：
      1. 浏览器 cookie：huizhixin.lingxing.com 域下的 authToken/auth-token/token + company_id/uid/zid
         —— 已登录的 profile 秒级成功（最可靠）
      2. WebStorage（localStorage/sessionStorage）：新版前端可能只写这里
      3. 网络请求监听：任何 lingxing.com 请求带 auth-token 请求头（同时补 x-ak-company-id/uid/zid）
      4. 网络响应监听：接口 JSON 内出现 company_id 时补全（仅解析小响应）
      5. 跳转 Listing 页并触发搜索，让页面发出 API 请求（最后兜底）

    注意：token 与 company_id 同时拿到才算「完整」；只拿到 token 时会提前返回不完整结果，
    由调用方用已知 company_id 兜底或提示重新登录（缺失 company_id 会导致无法保存账号）。
    """
    from urllib.parse import unquote
    captured = {"token": None, "company_id": None, "uid": None, "zid": None}

    _TOKEN_KEYS = ("auth-token", "authtoken", "token")
    _CID_KEYS = ("company_id", "companyid", "company-id", "x-ak-company-id")
    _UID_KEYS = ("uid", "x-ak-uid")
    _ZID_KEYS = ("zid", "x-ak-zid")

    def _complete() -> bool:
        return bool(captured["token"] and captured["company_id"])

    def _set_company_id(val):
        if val and not captured["company_id"]:
            captured["company_id"] = str(val).strip()

    def _set_uid(val):
        if val and not captured["uid"]:
            captured["uid"] = str(val).strip()

    def _set_zid(val):
        if val and not captured["zid"]:
            captured["zid"] = str(val).strip()

    def _apply_kv(key: str, val: str):
        """按 key 名归类 token/company_id/uid/zid（cookie 与 WebStorage 共用）"""
        key = (key or "").lower()
        if not val:
            return
        if key in _TOKEN_KEYS and _is_valid_token(val) and not captured["token"]:
            captured["token"] = unquote(val)
        elif key in _CID_KEYS:
            _set_company_id(unquote(val))
        elif key in _UID_KEYS:
            _set_uid(unquote(val))
        elif key in _ZID_KEYS:
            _set_zid(unquote(val))

    def _scan_obj(obj, depth: int = 0):
        """递归扫描 JSON（限深），补全 company_id/uid/zid"""
        if depth > 4 or captured["company_id"]:
            return
        if isinstance(obj, dict):
            _set_company_id(obj.get("company_id") or obj.get("companyId"))
            _set_uid(obj.get("uid"))
            _set_zid(obj.get("zid"))
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    _scan_obj(v, depth + 1)
        elif isinstance(obj, list):
            for v in obj[:5]:
                _scan_obj(v, depth + 1)

    def _scan_json_text(text: str):
        s = (text or "").strip()
        if not s or s[0] not in "{[":
            return
        try:
            _scan_obj(json.loads(s))
        except Exception:
            return

    def _capture_from_cookies():
        """从浏览器 cookie 直接读取登录态（最可靠路径）"""
        try:
            cookies = page.context.cookies()
        except Exception:
            return
        for c in cookies:
            name = c.get("name") or ""
            val = c.get("value") or ""
            _apply_kv(name, val)
            if name.lower() == "info":
                # 兼容：info cookie 内含 {"uid":..., "zid":..., "company_id":...}
                try:
                    info = json.loads(unquote(val))
                except Exception:
                    continue
                if isinstance(info, dict):
                    _set_company_id(info.get("company_id") or info.get("companyId"))
                    _set_uid(info.get("uid"))
                    _set_zid(info.get("zid"))

    def _capture_from_storage():
        """WebStorage 兜底：前端把登录态写在 localStorage/sessionStorage 时读取"""
        try:
            data = page.evaluate("""() => {
                const out = {};
                for (const store of [window.localStorage, window.sessionStorage]) {
                    try {
                        for (let i = 0; i < store.length; i++) {
                            const k = store.key(i);
                            if (!k) continue;
                            const v = store.getItem(k);
                            if (typeof v === 'string' && v.length <= 5000) out[k] = v;
                        }
                    } catch (e) {}
                }
                return out;
            }""")
        except Exception:
            return
        if not isinstance(data, dict):
            return
        for k, v in data.items():
            if not isinstance(v, str):
                continue
            _apply_kv(k, v)
            _scan_json_text(v)

    def _on_request(request):
        try:
            url = request.url or ""
            if "lingxing.com" not in url:
                return
            headers = request.all_headers()
        except Exception:
            return
        # 先取到的值生效：后续请求可能不带 company_id，避免把已捕获的值覆盖成空
        token = headers.get("auth-token", "")
        if _is_valid_token(token) and not captured["token"]:
            captured["token"] = token
        _set_company_id(headers.get("x-ak-company-id", ""))
        _set_uid(headers.get("x-ak-uid", ""))
        _set_zid(headers.get("x-ak-zid", ""))

    def _on_response(response):
        """响应体兜底：lingxing 接口 JSON 内出现 company_id 时补全（仅小响应）"""
        if captured["company_id"]:
            return
        try:
            if "lingxing.com" not in (response.url or ""):
                return
            headers = response.headers or {}
            if "json" not in (headers.get("content-type") or "").lower():
                return
            length = int(headers.get("content-length") or 0)
            if length > 200000:
                return
            body = response.json()
        except Exception:
            return
        _scan_obj(body)

    page.on("request", _on_request)
    page.on("response", _on_response)
    try:
        # 1) 立即读 cookie + WebStorage（已登录 profile 秒成功，无需任何请求）
        _capture_from_cookies()
        _capture_from_storage()
        if _complete():
            return captured

        # 2) 跳转 Listing / ERP 首页，等待网络请求或 cookie 写入
        _targets = (LISTING_URL, "https://huizhixin.lingxing.com/erp/")
        for _round, target in enumerate(_targets):
            try:
                page.goto(target, wait_until="domcontentloaded", timeout=30000)
            except Exception:
                logger.warning(f"跳转 {target} 超时，仍等待捕获请求...")
            time.sleep(2)

            try:
                if not _trigger_listing_search(page):
                    logger.info("未找到安全的列表搜索框，等待页面自动请求...")
            except Exception:
                logger.warning("搜索触发失败，等待页面自动请求...")

            for _ in range(wait_seconds):
                _capture_from_cookies()
                _capture_from_storage()
                if _complete():
                    break
                time.sleep(1)
            if _complete():
                break
            logger.warning(f"第 {_round + 1} 轮捕获 token={bool(captured['token'])} "
                           f"company_id={captured['company_id']!r} uid={captured['uid']!r}，重试...")

        return captured
    finally:
        # 摘掉监听，避免多次捕获累积 handler
        for _event, _fn in (("request", _on_request), ("response", _on_response)):
            try:
                page.remove_listener(_event, _fn)
            except Exception:
                pass


# ═══════════════════════ 登录流程（从 lingxing_auth 移植） ═══════════════════════

def _is_login_page(page) -> bool:
    """快速探测当前页面是否为登录页（查找登录表单特征元素）"""
    try:
        pwd = page.locator('input[placeholder="密码"]').first
        if pwd.count() > 0 and pwd.is_visible():
            return True
        user = page.locator('input[placeholder="手机号/用户名/邮箱"]').first
        if user.count() > 0 and user.is_visible():
            return True
    except Exception:
        pass
    return False


def _trigger_listing_search(page) -> bool:
    """触发 ERP 列表请求以捕获登录头；登录页上必须保持表单原样。"""
    if _is_login_page(page):
        logger.info("当前为领星登录页，跳过自动搜索，避免污染账号输入框")
        return False
    candidates = (
        'input[placeholder*="搜索"]',
        'input[placeholder*="请输入"]',
        'input[type="text"]',
    )
    for selector in candidates:
        try:
            loc = page.locator(selector)
            for index in range(min(loc.count(), 8)):
                item = loc.nth(index)
                if not item.is_visible():
                    continue
                item.click()
                time.sleep(0.2)
                item.fill("B0")
                item.press("Enter")
                return True
        except Exception:
            continue
    return False


def _dump_fail_state(page):
    """登录失败时记录页面状态（遮挡层/验证码/截图），便于排查"""
    try:
        frames = [(f.url or "")[:80] for f in page.frames if f != page.main_frame]
        logger.warning(f"[登录失败诊断] url={page.url[:100]} iframes={frames}")
        for sel in (".el-dialog", ".el-message-box", ".captcha", "[class*=captcha]", ".el-loading-mask"):
            try:
                loc = page.locator(sel)
                for i in range(min(loc.count(), 3)):
                    el = loc.nth(i)
                    if el.is_visible():
                        logger.warning(f"[登录失败诊断] 可见遮挡[{sel}]: {(el.inner_text() or '')[:60]!r}")
            except Exception:
                pass
        page.screenshot(path="diag_fill_fail.png", full_page=False)
        logger.warning("[登录失败诊断] 截图已保存 diag_fill_fail.png")
    except Exception:
        pass


def _fill_input_via_js(page, placeholder: str, value: str) -> bool:
    """JS 直填（绕过滑块验证码等遮挡层）：设置 value 并派发 input/change 事件（适配 Vue）"""
    try:
        return bool(page.evaluate("""(ph, val) => {
            const el = document.querySelector('input[placeholder="' + ph + '"]');
            if (!el) return false;
            el.focus();
            const proto = el.tagName === 'TEXTAREA'
                ? window.HTMLTextAreaElement.prototype
                : window.HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
            setter.call(el, val);
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            return true;
        }""", placeholder, value))
    except Exception:
        return False


def _find_visible_label(page, text: str):
    """查找包含指定文字的可见 Element UI checkbox label。"""
    selectors = (
        f'label.el-checkbox:has-text("{text}")',
        f'label:has-text("{text}")',
    )
    for selector in selectors:
        try:
            matches = page.locator(selector)
            for index in range(min(matches.count(), 8)):
                item = matches.nth(index)
                if item.is_visible():
                    return item
        except Exception:
            continue
    return None


def _checkbox_checked(control) -> bool:
    """兼容 Element UI 的隐藏 checkbox 和 label class 两种状态。"""
    try:
        input_box = control.locator('input[type="checkbox"]').first
        if input_box.count() > 0:
            return bool(input_box.is_checked())
    except Exception:
        pass
    try:
        classes = (control.get_attribute("class") or "").split()
        return "is-checked" in classes
    except Exception:
        return False


def _click_checkbox(control) -> bool:
    """点击 Element UI checkbox 的可见输入区域，失败时点击整个 label。"""
    try:
        box = control.locator(".el-checkbox__input").first
        if box.count() > 0 and box.is_visible():
            box.click(timeout=5000)
            return True
    except Exception:
        pass
    try:
        control.click(timeout=5000)
        return True
    except Exception:
        return False


def _ensure_login_checkboxes(page) -> None:
    """在点击登录前处理最新版登录页的两个勾选框。"""
    for text, required in (("5天内自动登录", False), ("阅读并同意", True)):
        control = _find_visible_label(page, text)
        if control is None:
            if required:
                logger.warning("登录页未找到“%s”勾选框，继续尝试登录", text)
            continue
        if _checkbox_checked(control):
            logger.info("登录勾选框已选中: %s", text)
            continue
        if _click_checkbox(control):
            time.sleep(config.LOGIN_ACTION_DELAY)
            logger.info("已勾选登录选项: %s", text)
        else:
            logger.warning("登录勾选框点击失败: %s", text)


def _do_login(browser, page, username: str, password: str) -> bool:
    try:
        page.goto(LOGIN_URL, wait_until="commit", timeout=30000)
    except Exception:
        pass
    time.sleep(2)

    # 切换账号登录标签
    try:
        tab = page.locator(SELECTORS["account_tab"]).first
        if tab.count() > 0 and tab.is_visible():
            tab.click(timeout=10000)
            time.sleep(config.LOGIN_ACTION_DELAY)
    except Exception:
        pass

    def _locator(primary_key: str, fb_key: str):
        el = page.locator(SELECTORS[primary_key]).first
        if el.count() > 0 and el.is_visible():
            return el
        fb = page.locator(SELECTORS[fb_key]).first
        return fb if fb.count() > 0 and fb.is_visible() else None

    def _wait_form_ready(loc) -> bool:
        """等待元素可交互（最多 120s，供人工处理滑块验证码/遮挡层）"""
        for _ in range(12):
            try:
                loc.click(timeout=3000)
                return True
            except Exception:
                time.sleep(2)
        return False

    try:
        u = _locator("username_input", "username_input_fb")
        if not u:
            logger.error("找不到账号输入框（页面结构可能变化）")
            return False
        try:
            if not _wait_form_ready(u):
                raise RuntimeError("登录表单被遮挡（可能弹出滑块验证码），等待人工处理超时")
            u.fill(username, timeout=30000)
        except Exception as e1:
            # 兜底：JS 直填
            logger.warning(f"常规填用户名失败({e1.__class__.__name__})，改用 JS 直填")
            _fill_input_via_js(page, "手机号/用户名/邮箱", username)
        time.sleep(config.LOGIN_ACTION_DELAY)

        p = _locator("password_input", "password_input_fb")
        if not p:
            logger.error("找不到密码输入框（页面结构可能变化）")
            return False
        try:
            if not _wait_form_ready(p):
                raise RuntimeError("密码框被遮挡（可能弹出滑块验证码），等待人工处理超时")
            p.fill(password, timeout=30000)
        except Exception as e2:
            logger.warning(f"常规填密码失败({e2.__class__.__name__})，改用 JS 直填")
            _fill_input_via_js(page, "密码", password)
        time.sleep(config.LOGIN_ACTION_DELAY)

        # 新版登录页要求在提交前处理自动登录和阅读同意两个 checkbox。
        _ensure_login_checkboxes(page)

        btn = _locator("login_btn", "login_btn_fb")
        if not btn:
            logger.error("找不到登录按钮（页面结构可能变化）")
            return False
        try:
            btn.click(timeout=30000)
        except Exception:
            # 兜底：强制点击（忽略遮挡层）
            try:
                btn.click(force=True, timeout=5000)
            except Exception as e3:
                logger.warning(f"登录按钮点击失败: {e3}")
                raise
        logger.info("已点击登录按钮")
        return True
    except Exception as e:
        logger.error(f"自动登录填写失败: {e}")
        _dump_fail_state(page)
        return False


# 鉴权/验证路径（这些路径上不算登录成功）
_2FA_AUTH_PATHS = ("/login", "/register", "/forgot", "/bindmobile", "/reset", "/bind")


def _detect_mfa(page) -> dict:
    """检测短信/邮箱或身份验证器 MFA 页面。"""
    try:
        code_input, verify_btn = _find_mfa_controls(page)
        if code_input is None or verify_btn is None:
            return {}
        body = (page.locator("body").inner_text() or "")
        is_totp = any(text in body for text in (
            "身份验证器", "动态验证码", "两步验证(MFA)", "两步验证（MFA）"
        ))
        m = re.search(r"(1\d{2}\*{4}\d{4}|\*{2,6}@[0-9a-zA-Z][0-9a-zA-Z.]*)", body)
        return {
            "type": "totp" if is_totp else "contact",
            "masked": "身份验证器" if is_totp else (m.group(1) if m else "绑定手机/邮箱"),
            "input": code_input,
            "button": verify_btn,
        }
    except Exception:
        return {}


def _find_mfa_controls(page):
    """兼容短信/邮箱和身份验证器的 MFA 页面元素定位。"""
    code_input = None
    for selector in (
        'input[placeholder*="验证码"]',
        'input[placeholder*="动态码"]',
        'input[aria-label*="验证码"]',
    ):
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible():
                code_input = loc
                break
        except Exception:
            continue
    if code_input is None:
        return None, None

    verify_btn = None
    for selector in (
        "button:has-text('验证并登录')",
        "button:has-text('验证登录')",
        "button:has-text('确认验证')",
        "button:has-text('提交验证')",
        "button:has-text('下一步')",
    ):
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible():
                verify_btn = loc
                break
        except Exception:
            continue
    return code_input, verify_btn


def _detect_2fa(page) -> str:
    """兼容旧调用：返回二次验证联系方式或身份验证器名称。"""
    return _detect_mfa(page).get("masked", "")


def _skip_bind_mobile(page) -> bool:
    """Skip optional mobile binding after authentication."""
    try:
        if "/bindmobile" not in (page.url or "").lower():
            return False
        for selector in (
            "button:has-text('跳过，暂不绑定')",
            "span:has-text('跳过，暂不绑定')",
            "button:has-text('跳过')",
        ):
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible():
                loc.click(timeout=5000)
                logger.info("已跳过领星手机号绑定")
                time.sleep(1)
                return True
    except Exception:
        pass
    return False


def _looks_logged_in(page) -> bool:
    """非 ERP 首页的账号（如采购），以"离开登录/验证页"作为进入系统的信号"""
    try:
        url = (page.url or "").lower()
        if "lingxing.com" not in url:
            return False
        path = url.split("lingxing.com", 1)[-1].split("?", 1)[0].split("#", 1)[0]
        if any(path.startswith(p) for p in _2FA_AUTH_PATHS):
            return False
        pwd = page.locator('input[placeholder="密码"]').first
        if pwd.count() > 0 and pwd.is_visible():
            return False
        code, _ = _find_mfa_controls(page)
        if code is not None:
            return False
        return True
    except Exception:
        return False


def _wait_for_mfa_clear(page, max_seconds: float) -> bool:
    """等待验证码提交后的页面跳转，避免过早判定为需要人工处理。"""
    deadline = time.time() + max(1.0, max_seconds)
    while time.time() < deadline:
        if not _detect_mfa(page):
            return True
        time.sleep(1)
    return not _detect_mfa(page)


def _handle_verify(page, timeout: int = 30, username: str = "") -> dict:
    """等待登录完成并处理各种弹窗（通过通用弹窗系统自动扫描）。

    返回 {"ok": bool, "two_factor": 掩码联系方式或""}
      - ok=True：已进入 ERP（/erp/）或离开所有鉴权页（适配非 ERP 模块的账号）
      - two_factor 非空：遇到「验证联系方式」二次验证页（需人工提交验证码）
    """
    two_factor = ""
    last_totp_code = ""
    totp_submitted_at = 0.0
    totp_attempts = 0
    for _ in range(timeout):
        # 弹窗系统自动扫描匹配（可能连续多个弹窗，优先全部处理）
        if _scan_and_handle_popups(page):
            time.sleep(1)
            continue
        if _skip_bind_mobile(page):
            continue

        mfa = _detect_mfa(page)
        if mfa:
            mfa_config = _get_mfa_config(username)
            if mfa_config and mfa.get("type") == "totp":
                try:
                    code = _generate_totp(
                        mfa_config["secret"], mfa_config["algorithm"]
                    )
                    if code and code != last_totp_code:
                        time.sleep(config.MFA_PAGE_SETTLE_DELAY)
                        mfa["input"].fill(code, timeout=10000)
                        time.sleep(config.MFA_SUBMIT_DELAY)
                        mfa["button"].click(timeout=10000)
                        last_totp_code = code
                        totp_submitted_at = time.time()
                        totp_attempts += 1
                        logger.info(f"账号 {username} 已自动提交身份验证器动态验证码")
                        # 领星 MFA 页在验证成功后不一定立即跳转，给页面留出
                        # 完整的结果处理和路由切换时间；不能只等 3 秒就判定失败。
                        _wait_for_mfa_clear(
                            page,
                            max(8.0, config.MFA_RESULT_WAIT),
                        )
                        continue
                    if (time.time() - totp_submitted_at) < 12.0:
                        logger.info(f"账号 {username} 的动态验证码已提交，等待页面跳转")
                        time.sleep(1)
                        continue
                except Exception as e:
                    logger.warning(f"账号 {username} 动态验证码提交失败: {e}")
            if not two_factor:
                two_factor = mfa.get("masked") or "二次验证"
                # 首次检测到二次验证 → 自动点击「获取验证码」发送短信/邮件验证码
                try:
                    btn = page.locator("button:has-text('获取验证码')").first
                    if btn.count() > 0 and btn.is_visible():
                        btn.click()
                        logger.info("已自动点击「获取验证码」，验证码已发送")
                except Exception:
                    pass
                logger.info(
                    f"检测到账号 {two_factor} 二次验证"
                    + ("（未配置 TOTP Secret）" if mfa.get("type") == "totp" and not mfa_config else "")
                )
            return {"ok": False, "two_factor": two_factor}

        url = (page.url or "").lower()
        if "/erp/" in url:
            logger.info("登录成功，已进入 ERP 系统")
            return {"ok": True, "two_factor": ""}
        if _looks_logged_in(page):
            logger.info(f"登录成功，已进入非 ERP 页面: {page.url[:120]}")
            return {"ok": True, "two_factor": ""}

        time.sleep(1)
    logger.error(f"登录流程超时，当前URL: {page.url[:120]}")
    return {"ok": False, "two_factor": two_factor}


# ═══════════════════════ 对外接口 ═══════════════════════

def _clear_popups(page, max_rounds: int = 15) -> None:
    """循环扫描处理当前页面的弹窗（如「我知道了」公告、MFA 引导等）。

    登录各阶段都可能弹窗：探测登录页前、填表前、登录后。
    统一用此函数在关键节点前清理，避免弹窗遮挡导致判断/填表失败。
    """
    for _ in range(max_rounds):
        if not _scan_and_handle_popups(page):
            break
        time.sleep(1)


def auto_login(user_id: str, username: str, password: str) -> dict:
    """为用户执行自动登录并捕获登录态，写入 Redis。

    浏览器操作必须在浏览器专用线程执行（Playwright 线程绑定），
    因此包装提交到 account_browser 的浏览器线程。
    """
    from . import account_browser
    return account_browser.call_browser(
        _auto_login_impl, user_id, username, password, timeout=900)


# ═══════════════════════ 二次验证（人工验证码）挂起会话 ═══════════════════════
_pending_2fa = {}
_PENDING_2FA_TTL = 900  # 秒，挂起会话有效期


def _register_pending_2fa(page, user_id: str, username: str, password: str, masked: str) -> str:
    """注册一个等待人工验证码的挂起会话，返回 session_id"""
    session_id = uuid.uuid4().hex
    _pending_2fa[session_id] = {
        "page": page,
        "user_id": user_id,
        "username": username,
        "password": password,
        "masked": masked,
        "submitted": False,
        "done": threading.Event(),
        "result": None,
        "expires": time.time() + _PENDING_2FA_TTL,
    }
    try:
        from . import account_browser
        account_browser.protect_browser(
            f"lx_account:{username}",
            seconds=_PENDING_2FA_TTL + 60,
        )
    except Exception:
        pass
    logger.info(f"账号 {username} 触发二次验证，已挂起会话等待人工验证码 (session={session_id[:8]}...)")
    return session_id


def submit_2fa_code(session_id: str, code: str) -> dict:
    """提交手机/邮箱验证码，继续被挂起的登录流程。

    Returns:
        {"token": ..., "company_id": ..., "uid": ...}
    """
    entry = _pending_2fa.get(session_id)
    if entry is None:
        raise ValueError("验证会话不存在或已过期，请重新发起登录")
    if time.time() > entry["expires"]:
        _pending_2fa.pop(session_id, None)
        raise ValueError("验证会话已过期，请重新发起登录")
    if entry["submitted"]:
        raise ValueError("该会话已提交过验证码，请勿重复提交")
    entry["submitted"] = True

    from . import account_browser
    try:
        account_browser.call_browser(_finish_2fa_login, entry, str(code).strip(), timeout=300)
    except Exception as e:
        _pending_2fa.pop(session_id, None)
        raise RuntimeError(f"二次验证登录失败: {e}")

    if not entry["done"].wait(timeout=240):
        _pending_2fa.pop(session_id, None)
        raise RuntimeError("二次验证登录超时，请重试")
    result = entry["result"]
    _pending_2fa.pop(session_id, None)
    if result is None:
        raise RuntimeError("二次验证登录失败，未知错误")
    if not result.get("success"):
        raise RuntimeError(result.get("message", "登录失败"))
    return result


def _finish_2fa_login(entry: dict, code: str):
    """（浏览器线程内执行）填入验证码 → 验证登录 → 捕获登录态并保存"""
    with _browser_lock:
        page = entry["page"]

        def _fail(msg):
            entry["result"] = {"success": False, "message": msg}
            entry["done"].set()

        try:
            _clear_popups(page)
            mfa = _detect_mfa(page)
            inp = mfa.get("input")
            btn = mfa.get("button")
            if inp is None:
                _fail("验证码输入框不存在，页面可能已变化，请重新登录")
                return
            inp.click()
            inp.fill(code)
            time.sleep(0.3)
            if btn is None:
                _fail("未找到「验证登录」按钮，页面可能已变化")
                return
            btn.click()
            logger.info(f"用户 {entry['user_id']} 已提交二次验证码，等待验证...")
            verify = _handle_verify(page, timeout=40)
            if not verify.get("ok"):
                _fail("验证码提交后登录流程超时（验证码可能错误或已失效），请重新登录")
                return
            state = _capture_login_state(page)
            if not state.get("token"):
                _fail("验证通过但未捕获到 auth-token，请检查账号是否有数据权限")
                return
            from . import token_manager
            token_manager.save_account(
                entry["user_id"],
                state.get("company_id") or "",
                state["token"],
                uid=state.get("uid") or "",
                username=entry["username"],
                password=entry["password"],
                zid=state.get("zid") or "",
            )
            entry["result"] = {
                "success": True,
                "token": state["token"],
                "company_id": state.get("company_id") or "",
                "uid": state.get("uid") or "",
            }
        except Exception as e:
            _fail(f"二次验证登录异常: {e}")
        entry["done"].set()


def _do_login_flow(page, user_id: str, username: str, password: str) -> dict:
    """完整登录流程：填表 → 等待进入系统 → 二次验证 → 捕获登录态。

    Returns:
        成功: {"token", "company_id", "uid"}
        遇二次验证: {"two_factor_required": True, "verify_session", "masked_contact"}
    """
    _clear_popups(page)
    logger.info(f"用户 {user_id} 未登录，开始自动登录...")
    if not _do_login(None, page, username, password):
        raise RuntimeError("自动登录填写失败（登录页结构可能变化）")
    verify = _handle_verify(page, username=username)
    if verify.get("two_factor"):
        session_id = _register_pending_2fa(page, user_id, username, password, verify["two_factor"])
        return {"two_factor_required": True, "verify_session": session_id,
                "masked_contact": verify["two_factor"]}
    if not verify.get("ok"):
        raise RuntimeError("登录流程超时或失败（账号密码错误或二次认证未通过）")
    state = _capture_login_state(page)
    if not state.get("token"):
        raise RuntimeError("登录成功但未捕获到 auth-token（请确认账号已登录且有数据权限，或稍后重试）")
    return state


def _auto_login_impl(user_id: str, username: str, password: str) -> dict:
    """自动登录实现（在浏览器专用线程内执行）。

    策略（避免依赖 URL 判断，适配慢加载的 ERP 页面）：
      1. 跳转 Listing 页 → 先清弹窗（「我知道了」等可能遮挡）→ 探测登录页
      2. 若为登录页 → 完整登录流程（含二次验证检测）
      3. 否则视为可能已登录 → 尝试捕获 token（context 仍有效则秒成功）
      4. 捕获失败兜底执行登录；登录后再捕获，仍失败则报错

    返回 {"token", "company_id", "uid"}；
    若账号开启二次验证则返回 {"two_factor_required": True, "verify_session", "masked_contact"}。
    """
    with _browser_lock:
        # 按「目标领星账号」取独立浏览器 context（每账号独立 CDP 端口浏览器）
        from . import account_browser
        ctx, temp_key = _get_context_for_login(user_id, username)

        # 挑选一个仍有效的页面（上次登录的窗口可能已被手动关闭）
        page = None
        try:
            for p in ctx.pages:
                try:
                    _ = p.url
                    page = p
                    break
                except Exception:
                    continue
        except Exception:
            pass
        if page is None:
            try:
                page = ctx.new_page()
            except Exception:
                # context 已失效（窗口被关闭）→ 强制重建账号浏览器
                logger.warning(f"账号 {temp_key} 浏览器已失效，强制重建...")
                account_browser.release_browser(temp_key)
                ctx = account_browser.get_context(temp_key)
                page = ctx.new_page()

        # 跳转 listing 页并探测登录状态
        try:
            page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            pass
        time.sleep(2)

        # 「我知道了」等弹窗可能先出现并遮挡登录表单，先清理再判断
        _clear_popups(page)
        if not _is_login_page(page) and _scan_and_handle_popups(page):
            # 清完弹窗后再确认一次登录状态（弹窗可能遮挡了表单元素）
            _clear_popups(page)
            time.sleep(1)

        if _is_login_page(page):
            result = _do_login_flow(page, user_id, username, password)
        else:
            # 可能已登录 → 先清理残留弹窗（bindMobile 绑定手机、MFA 弹窗等），再尝试捕获
            _clear_popups(page)
            result = _capture_login_state(page, wait_seconds=10)
            if not result.get("token"):
                logger.info(f"用户 {user_id} 未检测到有效登录态，兜底执行登录...")
                result = _do_login_flow(page, user_id, username, password)

        # 二次验证挂起 → 原样返回，由 /api/auth/verify 继续
        if isinstance(result, dict) and result.get("two_factor_required"):
            logger.info(f"用户 {user_id} 触发二次验证，已挂起等待人工验证码")
            return result

        # 写入存储：保存该领星账号登录态（含账号快照+当前账号+兼容旧key）
        from . import token_manager
        company_id = (result.get("company_id") or "").strip()
        if not company_id:
            # 兜底：该领星账号此前登录过 → 复用已知 company_id
            # （账号按领星用户名隔离，同一用户名 company_id 稳定）
            company_id = token_manager.find_known_company_id(username)
            if company_id:
                logger.warning(f"用户 {user_id} 本次未捕获到 company_id，"
                               f"复用已知值 company_id={company_id}（领星账号 {username}）")
        if not company_id:
            raise RuntimeError(
                f"未捕获到 company_id，无法保存领星账号「{username}」的登录态"
                "（浏览器登录态可能已失效，请重新登录该领星账号后重试）")
        token_manager.save_account(
            user_id,
            company_id,
            result["token"],
            uid=result.get("uid") or "",
            username=username,
            password=password,
            zid=result.get("zid") or "",
        )

        logger.info(f"用户 {user_id} 自动登录成功: token={result['token'][:15]}..., "
                    f"company_id={company_id}, uid={result.get('uid')}")
        return {
            "token": result["token"],
            "company_id": company_id,
            "uid": result.get("uid") or "",
        }


def refresh_token(user_id: str) -> Optional[dict]:
    """token 过期时自动重登并刷新登录态（用已保存凭证）"""
    cred = get_credentials(user_id)
    if not cred or not cred.get("username"):
        logger.warning(f"用户 {user_id} 无保存凭证，无法自动刷新 token")
        return None
    try:
        state = auto_login(user_id, cred["username"], cred["password"])
        return state
    except Exception as e:
        logger.error(f"用户 {user_id} 自动刷新 token 失败: {e}")
        return None


def logout_browser(user_id: str):
    """登出时仅清理该代理用户的领星登录态（不关闭浏览器 context）。

    context 按领星账号共享，一个用户登出不能关闭其他共用该账号用户的登录态；
    context 生命周期由浏览器进程管理（浏览器退出自动释放）。
    """
    from . import token_manager
    token_manager.clear_lingxing_token(user_id)
    logger.info(f"用户 {user_id} 领星登录态已清理（浏览器 context 保留共享）")


def capture_account_token(username: str) -> Optional[dict]:
    """按领星账号直连调用时的登录态重捕：打开该账号浏览器，若已登录则从 cookie 捕获并刷新全局账号库。

    （等价 scrape_lingxing：直接使用账号浏览器里的登录态，不依赖任何代理用户绑定）
    """
    from . import account_browser
    try:
        return account_browser.call_browser(
            _capture_account_token_impl, username, timeout=300)
    except Exception as e:
        logger.error(f"账号 {username} 登录态重捕失败: {e}")
        return None


def _capture_account_token_impl(username: str) -> Optional[dict]:
    """（浏览器线程内）打开账号浏览器 → cookie 捕获 → 写入全局账号库"""
    with _browser_lock:
        from . import account_browser
        ctx = account_browser.get_context(f"lx_account:{username}")
        page = None
        try:
            for p in ctx.pages:
                try:
                    _ = p.url
                    page = p
                    break
                except Exception:
                    continue
        except Exception:
            pass
        if page is None:
            try:
                page = ctx.new_page()
            except Exception:
                account_browser.release_browser(f"lx_account:{username}")
                ctx = account_browser.get_context(f"lx_account:{username}")
                page = ctx.new_page()
        try:
            page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            pass
        state = _capture_login_state(page, wait_seconds=10)
        if not state.get("token"):
            logger.warning(f"账号 {username} 浏览器内未发现有效登录态")
            return None
        from . import token_manager
        if not (state.get("company_id") or "").strip():
            known = token_manager.find_known_company_id(username)
            if known:
                logger.warning(f"账号 {username} 未捕获到 company_id，复用已知值 company_id={known}")
                state["company_id"] = known
        token_manager.save_global_account(
            username, state["token"],
            company_id=state.get("company_id") or "",
            uid=state.get("uid") or "",
            zid=state.get("zid") or "",
        )
        logger.info(f"账号 {username} 登录态已重捕并更新全局账号库")
        return state


def close_account_context(user_id: str):
    """释放用户所属领星账号的浏览器（管理操作：释放端口/关闭浏览器）"""
    account_key = _get_account_key(user_id)
    from . import account_browser
    account_browser.release_browser(account_key)
    logger.info(f"领星账号 {account_key} 的浏览器已释放")
