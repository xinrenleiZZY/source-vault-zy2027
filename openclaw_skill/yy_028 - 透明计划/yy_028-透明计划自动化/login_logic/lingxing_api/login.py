"""领星 ERP 登录模块 — 纯页面操作，无需抓取 API 鉴权头。"""

from __future__ import annotations

import json
import time
from typing import Any

from .browser import BrowserSession
from .config import LingxingConfig
from .utils import compact_text, log

LOGIN_SIGNALS = ["平台仓", "库存明细", "ERP", "首页", "导出中心", "领星", "Lingxing"]


# ═══════════════════════════════════════════════════════════════
#  登录状态检测
# ═══════════════════════════════════════════════════════════════

def is_lingxing_logged_in(session: BrowserSession) -> bool:
    current_url = session.current_url()
    if "login" in current_url.lower():
        return False
    if _login_input(session, "username") and _login_input(session, "password"):
        return False
    text = session.body_text()
    return any(item in text for item in LOGIN_SIGNALS)


def _login_input(session: BrowserSession, kind: str) -> Any | None:
    if kind == "username":
        xpaths = [
            "//input[contains(@placeholder, '账号') or contains(@placeholder, '用户名') or contains(@placeholder, '手机号') or contains(@name, 'email') or contains(@placeholder, 'Email')]",
            "//*[@id='app']//div[contains(@class,'loginForm')]//input[not(@type='password')]",
            "/html/body/div[2]/div/div[1]/div/div[2]/div[2]/form/div[1]//input",
        ]
    else:
        xpaths = [
            "//*[@id='app']//div[contains(@class,'loginForm')]//form//input[@type='password' or contains(@placeholder,'密码')]",
            "/html/body/div[2]/div/div[1]/div/div[2]/div[2]/form/div[2]/div/div[1]/input",
            "//input[@type='password' or contains(@placeholder, '密码') or contains(@placeholder, 'password')]",
        ]
    for xpath in xpaths:
        element = session.find_xpath(xpath, 2)
        if element:
            return element
    return None


# ═══════════════════════════════════════════════════════════════
#  登录执行
# ═══════════════════════════════════════════════════════════════

def ensure_lingxing_login(session: BrowserSession, config: LingxingConfig) -> None:
    """确保领星已登录。直接在当前页面操作，不抓 API。"""
    log("检查领星登录状态。")
    username_el = _login_input(session, "username")
    password_el = _login_input(session, "password")

    if username_el and password_el:
        if not config.username or not config.password:
            raise ValueError("检测到领星登录页，但配置中缺少 lingxing.username 或 lingxing.password。")
        log("检测到领星登录页，开始自动填写账号密码。")
        _fill_login_input(session, username_el, config.username, "领星账号")
        _fill_login_input(session, password_el, config.password, "领星密码")
        _ensure_read_and_agree(session)
        session.click_xpath(
            "//*[normalize-space()='登录']/ancestor-or-self::button[1] | //*[normalize-space()='登录']",
            "点击领星登录按钮", 8,
        )

    ok = session.wait_until(
        lambda: _handle_bind_mobile_page(session)
        or _dismiss_mfa_dialogs(session)
        or is_lingxing_logged_in(session),
        timeout=config.login_timeout_seconds,
    )
    if not ok:
        log(f"领星登录等待超时：url={session.current_url()}，body前500={compact_text(session.body_text(), 500)}。")
        raise TimeoutError("领星登录等待超时，未进入首页。")
    log(f"领星已进入首页：url={session.current_url()}。")
    _disable_floating_panels(session)


def _fill_login_input(session: BrowserSession, element: Any, value: str, desc: str) -> None:
    """填写登录输入框。使用 JS 注入绕过前端框架的值劫持（Playwright evaluate 兼容）。"""
    is_pwd = "密码" in desc
    session.click(element, f"聚焦{desc}")

    if is_pwd:
        # 密码用 CDP 输入更可靠
        run_cdp = getattr(session.page, "run_cdp", None)
        if run_cdp:
            try:
                run_cdp("Input.insertText", text=value)
                time.sleep(0.2)
            except Exception:
                session.page.run_js(
                    """(args) => {
                        const el = args[0], val = args[1];
                        el.value = val;
                        el.dispatchEvent(new Event('input', {bubbles:true}));
                    }""",
                    element, value,
                )
        else:
            session.page.run_js(
                """(args) => {
                    const el = args[0], val = args[1];
                    el.value = val;
                    el.dispatchEvent(new Event('input', {bubbles:true}));
                }""",
                element, value,
            )
    else:
        session.page.run_js(
            """(args) => {
                const el = args[0], val = args[1];
                const d = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')
                    || Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
                if (d && d.set) d.set.call(el, val);
                else el.value = val;
                el.dispatchEvent(new InputEvent('input', {bubbles:true, cancelable:true, inputType:'insertText', data:val}));
                el.dispatchEvent(new Event('change', {bubbles:true}));
            }""",
            element, value,
        )

    log(f"{desc}已填写。")


def _ensure_read_and_agree(session: BrowserSession) -> None:
    """勾选登录页的「阅读并同意」（含领星ERP条款与条件、隐私条款），已勾选则跳过。

    旧版本没有这段逻辑，新注册/清缓存后首次登录会因未勾选而无法提交。
    找不到该复选框或点击失败时只记日志，不影响后续登录流程。
    """
    label = session.find_xpath(
        "//label[contains(@class,'el-checkbox')][contains(.,'阅读并同意')]", 1
    )
    if not label:
        return
    try:
        target = label.query_selector("xpath=.//span[contains(@class,'el-checkbox__input')]") or label
        classes = (target.get_attribute("class") or "") + (label.get_attribute("class") or "")
        if "is-checked" in classes:
            log("「阅读并同意」已勾选，跳过。")
            return
        session.click(target, "勾选阅读并同意")
        log("已勾选：阅读并同意（领星ERP条款与条件 / 隐私条款）。")
    except Exception as e:
        log(f"勾选「阅读并同意」失败（继续登录流程）：{e}")


# ═══════════════════════════════════════════════════════════════
#  页面辅助
# ═══════════════════════════════════════════════════════════════

def ensure_page(
    session: BrowserSession,
    url: str,
    url_keyword: str = "",
    label: str = "目标页面",
    wait_seconds: float = 3,
) -> None:
    """确保浏览器在当前页面，不在则跳转。"""
    current_url = session.current_url()
    if url_keyword and url_keyword in current_url:
        log(f"当前已在{label}：{current_url}。")
        _disable_floating_panels(session)
        return

    log(f"打开{label}：{url}")
    for attempt in range(1, 4):
        if attempt == 1:
            session.get(url, wait_seconds)
        elif attempt == 2:
            try:
                session.page.run_js("(u) => { window.location.href = u; }", url)
            except Exception:
                session.get(url, wait_seconds)
            time.sleep(wait_seconds)
        else:
            session.get(url, wait_seconds)

        current_url = session.current_url()
        if not url_keyword or url_keyword in current_url:
            log(f"已打开{label}：attempt={attempt}，url={current_url}。")
            _disable_floating_panels(session)
            return

    _disable_floating_panels(session)


def _disable_floating_panels(session: BrowserSession) -> None:
    """关闭页面上的浮动面板（引导蒙层、弹窗等）。"""
    try:
        session.page.run_js("""
            for (const selector of [
                '.guide-mask', '.driver-popover', '.el-message-box__wrapper',
                '.el-dialog__wrapper', '.message-panel', '.ai-right-contain',
                '.ai-shared-iframe-host', '#ai-shared-iframe-id'
            ]) {
                for (const node of document.querySelectorAll(selector)) {
                    node.style.display = 'none';
                    node.style.visibility = 'hidden';
                    node.style.pointerEvents = 'none';
                }
            }
        """)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
#  绑定手机号页面处理
# ═══════════════════════════════════════════════════════════════

def _handle_bind_mobile_page(session: BrowserSession) -> bool:
    current_url = session.current_url()
    if "bindmobile" not in current_url.lower():
        return False

    log(f"检测到领星绑定手机号页面：url={current_url}")
    _dismiss_mfa_dialog(session)

    # 点击"跳过，暂不绑定"
    skip_btn = _first_xpath(
        session,
        [
            "//*[@id='reset-password']/div[1]/div[4]/button",
            "/html/body/div[2]/div/div[1]/div[4]/button",
            "//*[contains(normalize-space(.), '暂不绑定')]/ancestor-or-self::button[1]",
            "//*[contains(normalize-space(.), '暂不绑定')]",
        ],
        10,
    )
    if not skip_btn:
        log(f"未找到跳过按钮：{compact_text(session.body_text(), 500)}")
        return False
    session.click(skip_btn, "点击跳过绑定")

    # 点击"完成登录"
    complete_btn = _first_xpath(
        session,
        [
            "//*[@id='reset-password']/div[1]/button",
            "/html/body/div[2]/div/div[1]/button",
            "//*[normalize-space()='完成登录']/ancestor-or-self::button[1]",
            "//*[normalize-space()='完成登录']",
        ],
        15,
    )
    if not complete_btn:
        log(f"未找到完成登录按钮：{compact_text(session.body_text(), 500)}")
        return False
    session.click(complete_btn, "点击完成登录")
    return session.wait_until(lambda: is_lingxing_logged_in(session), timeout=20)


def _dismiss_mfa_dialogs(session: BrowserSession) -> bool:
    """处理登录后的 MFA 设备设置/绑定手机弹窗（在任意页面弹出）

    按序扫描并点击可见按钮：
        "我知道了" -> "跳过，暂不绑定" -> "跳过" -> "完成登录"
    每点击一个返回 True（继续等待循环扫描下一个），直到进入 ERP。
    """
    btn_xpaths = [
        "//button[normalize-space()='我知道了']",
        "//button[contains(normalize-space(.), '跳过，暂不绑定')]",
        "//button[contains(normalize-space(.), '跳过')]",
        "//button[normalize-space()='完成登录']",
    ]
    for xpath in btn_xpaths:
        btn = session.find_xpath(xpath, 0)
        if btn:
            try:
                if not btn.is_visible():
                    continue
            except Exception:
                continue
            session.click(btn, "关闭登录弹窗")
            log(f"已关闭登录弹窗按钮: {xpath}")
            time.sleep(0.8)
            return True
    return False


def _dismiss_mfa_dialog(session: BrowserSession) -> bool:
    btn = _first_xpath(
        session,
        [
            "/html/body/div[6]/div/div[2]/div/button",
            "//div[contains(@class, 'mfa-dialog')]//button[normalize-space()='我知道了']",
            "//button[normalize-space()='我知道了']",
        ],
        5,
    )
    if not btn:
        return False
    log('检测到 MFA 提示弹窗，点击"我知道了"。')
    session.click(btn, "点击我知道了")
    time.sleep(0.5)
    return True


def _first_xpath(session: BrowserSession, xpaths: list[str], timeout: int) -> Any | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for xpath in xpaths:
            element = session.find_xpath(xpath, 0)
            if element:
                return element
        time.sleep(0.5)
    return None
