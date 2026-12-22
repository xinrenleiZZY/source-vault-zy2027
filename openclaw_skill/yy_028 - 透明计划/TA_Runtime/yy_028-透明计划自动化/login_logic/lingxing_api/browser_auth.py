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
import logging
import os
import sys
import threading
import time

from . import config, storage

logger = logging.getLogger(__name__)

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

_browser = None
_pw = None
_contexts = {}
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
    return False


# ═══════════════════════ 浏览器连接（单例 + 自动重连） ═══════════════════════

def _ensure_browser():
    """获取 CDP 浏览器连接（单例，失败自动重连）"""
    global _browser, _pw
    with _browser_lock:
        if _browser is not None:
            return _browser
        from playwright.sync_api import sync_playwright
        _pw = sync_playwright().start()
        try:
            _browser = _pw.chromium.connect_over_cdp(
                f"http://{config.LX_CDP_HOST}:{config.LX_CDP_PORT}")
        except Exception as e:
            _pw.stop()
            _pw = None
            raise ConnectionError(
                f"CDP 连接失败({config.LX_CDP_HOST}:{config.LX_CDP_PORT})，"
                f"请先启动浏览器: python -m browser_api.browser_starter --port {config.LX_CDP_PORT}。原因: {e}")
        logger.info(f"CDP 浏览器已连接: {config.LX_CDP_HOST}:{config.LX_CDP_PORT}")
        return _browser


def _get_context(user_id: str):
    """获取用户的独立浏览器上下文（不存在则创建，登录态隔离）"""
    with _browser_lock:
        if user_id in _contexts and _contexts[user_id] is not None:
            return _contexts[user_id]
        browser = _ensure_browser()
        try:
            ctx = browser.new_context(locale="zh-CN")
        except Exception as e:
            # 连接可能失效，重置后重试一次
            _reset_browser()
            browser = _ensure_browser()
            ctx = browser.new_context(locale="zh-CN")
        _contexts[user_id] = ctx
        logger.info(f"为用户 {user_id} 创建独立浏览器上下文")
        return ctx


def _reset_browser():
    global _browser, _pw, _contexts
    with _browser_lock:
        try:
            if _pw:
                _pw.stop()
        except Exception:
            pass
        _browser = None
        _pw = None
        _contexts = {}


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
    logger.info(f"领星凭证已保存: {user_id}")


def get_credentials(user_id: str) -> dict | None:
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
    """跳转 Listing 页面，捕获 showOnline 请求头中的 auth-token / company_id / uid

    最多尝试 2 轮（跳转+触发搜索），提高捕获成功率。
    """
    captured = {"token": None, "company_id": None, "uid": None}

    def _on_request(request):
        try:
            url = request.url or ""
        except Exception:
            return
        if "showOnline" not in url:
            return
        try:
            headers = request.all_headers()
        except Exception:
            return
        token = headers.get("auth-token", "")
        company_id = headers.get("x-ak-company-id", "")
        uid = headers.get("x-ak-uid", "")
        if token:
            captured["token"] = token
            captured["company_id"] = company_id
            captured["uid"] = uid

    page.on("request", _on_request)
    for _round in range(2):
        try:
            page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            logger.warning("跳转 Listing 超时，仍等待捕获请求...")
        time.sleep(2)

        # 触发搜索以强制发出 showOnline 请求
        try:
            si = page.locator('input[type="text"]').first
            if si.count() > 0 and si.is_visible():
                si.click()
                time.sleep(0.3)
                si.fill("B0")
                si.press("Enter")
        except Exception:
            logger.warning("搜索触发失败，等待页面自动请求...")

        for _ in range(wait_seconds):
            if captured["token"]:
                break
            time.sleep(1)
        if captured["token"]:
            break
        logger.warning(f"第 {_round + 1} 轮未捕获到 token，重试...")

    return captured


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
            tab.click()
            time.sleep(0.8)
    except Exception:
        pass

    def _locator(primary_key: str, fb_key: str):
        el = page.locator(SELECTORS[primary_key]).first
        if el.count() > 0 and el.is_visible():
            return el
        fb = page.locator(SELECTORS[fb_key]).first
        return fb if fb.count() > 0 and fb.is_visible() else None

    try:
        u = _locator("username_input", "username_input_fb")
        if not u:
            logger.error("找不到账号输入框（页面结构可能变化）")
            return False
        u.click()
        time.sleep(0.3)
        u.fill(username)
        time.sleep(0.3)

        p = _locator("password_input", "password_input_fb")
        if not p:
            logger.error("找不到密码输入框（页面结构可能变化）")
            return False
        p.click()
        time.sleep(0.3)
        p.fill(password)
        time.sleep(0.3)

        btn = _locator("login_btn", "login_btn_fb")
        if not btn:
            logger.error("找不到登录按钮（页面结构可能变化）")
            return False
        btn.click()
        logger.info("已点击登录按钮")
        return True
    except Exception as e:
        logger.error(f"自动登录填写失败: {e}")
        return False


def _handle_verify(page, timeout: int = 30) -> bool:
    """等待登录完成并处理各种弹窗（通过通用弹窗系统自动扫描）。

    循环内：
      1. 扫描并处理已注册弹窗（MFA、二次认证、公告、升级提示等）
      2. 进入 ERP 页面即视为登录成功
    """
    for _ in range(timeout):
        # 弹窗系统自动扫描匹配（可能连续多个弹窗，优先全部处理）
        if _scan_and_handle_popups(page):
            time.sleep(1)
            continue

        url = (page.url or "").lower()
        if "/erp/" in url:
            logger.info("登录成功，已进入 ERP 系统")
            return True

        time.sleep(1)
    logger.error(f"登录流程超时，当前URL: {page.url[:120]}")
    return False


# ═══════════════════════ 对外接口 ═══════════════════════

def auto_login(user_id: str, username: str, password: str) -> dict:
    """为用户执行自动登录并捕获登录态，写入 Redis。

    策略（避免依赖 URL 判断，适配慢加载的 ERP 页面）：
      1. 跳转 Listing 页快速探测：若为登录页 → 直接执行完整登录流程
      2. 否则视为可能已登录 → 尝试捕获 token（context 仍有效则秒成功）
      3. 捕获失败兜底执行登录；登录后再捕获，仍失败则报错

    成功返回 {"token": ..., "company_id": ..., "uid": ...}，失败抛异常。
    """
    with _browser_lock:
        browser = _ensure_browser()
        ctx = _get_context(user_id)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        # 跳转 listing 页并探测登录状态
        try:
            page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            pass
        time.sleep(2)

        if _is_login_page(page):
            # 未登录 → 直接执行登录流程
            logger.info(f"用户 {user_id} 未登录，开始自动登录...")
            if not _do_login(browser, page, username, password):
                raise RuntimeError("自动登录填写失败（登录页结构可能变化）")
            if not _handle_verify(page):
                raise RuntimeError("登录流程超时或失败（账号密码错误或二次认证未通过）")
            state = _capture_login_state(page)
            if not state.get("token"):
                raise RuntimeError("登录成功但未捕获到 auth-token（页面未发出 showOnline 请求）")
        else:
            # 可能已登录 → 先清理残留弹窗（bindMobile 绑定手机、MFA 弹窗等），再尝试捕获
            for _ in range(15):
                if not _scan_and_handle_popups(page):
                    break
                time.sleep(1)
            state = _capture_login_state(page, wait_seconds=10)
            if not state.get("token"):
                logger.info(f"用户 {user_id} 未检测到有效登录态，兜底执行登录...")
                if not _do_login(browser, page, username, password):
                    raise RuntimeError("自动登录填写失败（登录页结构可能变化）")
                if not _handle_verify(page):
                    raise RuntimeError("登录流程超时或失败（账号密码错误或二次认证未通过）")
                state = _capture_login_state(page)
                if not state.get("token"):
                    raise RuntimeError("登录成功但未捕获到 auth-token（页面未发出 showOnline 请求）")

        # 写入 Redis：token + 身份信息 + 凭证
        from . import token_manager
        token_manager.set_lingxing_token(user_id, state["token"])
        if state.get("company_id"):
            token_manager.update_user_identity(user_id, company_id=state["company_id"])
        if state.get("uid"):
            token_manager.update_user_identity(user_id, uid=state["uid"])
        save_credentials(user_id, username, password)

        logger.info(f"用户 {user_id} 自动登录成功: token={state['token'][:15]}..., "
                    f"company_id={state.get('company_id')}, uid={state.get('uid')}")
        return {
            "token": state["token"],
            "company_id": state.get("company_id") or "",
            "uid": state.get("uid") or "",
        }


def refresh_token(user_id: str) -> dict | None:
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
    """关闭用户浏览器上下文（登出或注销时调用）"""
    with _browser_lock:
        ctx = _contexts.pop(user_id, None)
        if ctx is not None:
            try:
                ctx.close()
            except Exception:
                pass
            logger.info(f"用户 {user_id} 浏览器上下文已关闭")