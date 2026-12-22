"""Playwright(sync) 实现的 BrowserSession 适配层

lingxing_api 的登录逻辑按 BrowserSession 协议（DrissionPage 风格）编写，
本适配层让它可以驱动通过 CDP 连接的 Chrome / 紫鸟浏览器：
    - find_xpath / visible_xpaths / click_xpath / wait_until / body_text ...
    - page.run_js / page.run_cdp

安全说明：close() 只关闭本会话新建的页面并断开 Playwright 驱动，
不会关闭用户已有的浏览器。
"""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from playwright.sync_api import sync_playwright


class _SyncPageWrapper:
    """暴露 run_js / run_cdp / url 的页面包装"""

    def __init__(self, page):
        self._page = page

    @property
    def url(self) -> str:
        return self._page.url

    def run_js(self, script: str, *args) -> Any:
        # Playwright evaluate 只接受单个 arg（或 dict），多参数需打包为列表
        if len(args) == 0:
            return self._page.evaluate(script)
        if len(args) == 1:
            return self._page.evaluate(script, args[0])
        return self._page.evaluate(script, list(args))

    def run_cdp(self, method: str, **params) -> Any:
        session = self._page.context.new_cdp_session(self._page)
        return session.send(method, params or {})


class PlaywrightSyncSession:
    """通过 CDP 附着已有浏览器，实现 BrowserSession 协议（同步 API）"""

    def __init__(self, cdp_url: str):
        self.cdp_url = cdp_url
        self.driver = None
        self.open_result: dict[str, Any] | None = None
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.connect_over_cdp(cdp_url)
        self._context = self._browser.contexts[0]
        self._page = self._context.new_page()
        self.page = _SyncPageWrapper(self._page)

    # ── 导航 ──
    def get(self, url: str, wait_seconds: float = 2) -> None:
        self._page.goto(url, wait_until="commit", timeout=45000)
        time.sleep(wait_seconds)

    def refresh(self, wait_seconds: float = 2) -> None:
        self._page.reload(wait_until="commit")
        time.sleep(wait_seconds)

    def current_url(self) -> str:
        return self._page.url

    def body_text(self) -> str:
        try:
            return self._page.evaluate("document.body ? document.body.innerText : ''")
        except Exception:
            return ""

    # ── 等待 ──
    def wait_until(
        self,
        condition: Callable[[], Any],
        timeout: int = 30,
        interval: float = 0.5,
    ) -> Any:
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            last = condition()
            if last:
                return last
            time.sleep(interval)
        return last

    # ── 元素定位 ──
    def _locator(self, xpath: str):
        return self._page.locator(f"xpath={xpath}")

    def find_xpath(self, xpath: str, timeout: int = 0) -> Any | None:
        loc = self._locator(xpath)
        try:
            if timeout and timeout > 0:
                loc.first.wait_for(state="visible", timeout=timeout * 1000)
            if loc.count() > 0:
                return loc.first.element_handle()
        except Exception:
            pass
        return None

    def visible_xpaths(self, xpath: str) -> list[Any]:
        loc = self._locator(xpath)
        result = []
        try:
            for i in range(loc.count()):
                h = loc.nth(i).element_handle()
                if h.is_visible():
                    result.append(h)
        except Exception:
            pass
        return result

    def click(self, element: Any, desc: str = "") -> None:
        try:
            element.click()
        except Exception:
            try:
                self._page.evaluate("(el) => el.click()", element)
            except Exception:
                raise

    def click_xpath(self, xpath: str, desc: str, timeout: int = 30) -> Any:
        deadline = time.time() + timeout
        while time.time() < deadline:
            element = self.find_xpath(xpath, 0)
            if element:
                self.click(element, desc)
                return element
            time.sleep(0.5)
        raise TimeoutError(f"未找到元素: {desc} ({xpath})")

    # ── 关闭（安全：只关本会话页面，不关用户浏览器） ──
    def close(self) -> None:
        try:
            self._page.close()
        except Exception:
            pass
        try:
            self._pw.stop()
        except Exception:
            pass
