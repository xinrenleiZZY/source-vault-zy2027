"""浏览器管理器 - 复用自全流程V1/core/browser.py"""

import asyncio
import os
from typing import Optional
from dataclasses import dataclass, field
from playwright.async_api import async_playwright, Page, BrowserContext

from config.settings import BROWSER


@dataclass
class BrowserConfig:
    headless: bool = False
    user_data_dir: str = BROWSER["user_data_dir"]
    channel: str = BROWSER["channel"]
    locale: str = BROWSER["locale"]
    timeout: int = BROWSER["timeout"]


class BrowserManager:
    """Playwright 浏览器管理器，支持持久化上下文和 CDP 连接"""

    def __init__(self, config: BrowserConfig = None):
        self.config = config or BrowserConfig()
        self.playwright = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._cdp = False
        self._created_pages: list = []

    async def launch(self) -> Page:
        """启动浏览器（持久化上下文模式）"""
        self.playwright = await async_playwright().start()
        os.makedirs(self.config.user_data_dir, exist_ok=True)

        self.context = await self.playwright.chromium.launch_persistent_context(
            user_data_dir=self.config.user_data_dir,
            channel=self.config.channel,
            headless=self.config.headless,
            no_viewport=True,
            locale=self.config.locale,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        self.page = await self.context.new_page()
        self.page.set_default_timeout(self.config.timeout)
        return self.page

    async def connect_cdp(self, cdp_url: str) -> Page:
        """通过 CDP 连接已有浏览器（如紫鸟浏览器）"""
        self.playwright = await async_playwright().start()
        self.context = await self.playwright.chromium.connect_over_cdp(cdp_url)
        self._cdp = True
        self._cdp_url = cdp_url

        # 优先复用已有的普通标签页（用户登录后的 transparency 页面等），
        # 避免新建标签页导航时被紫鸟扩展 newtab 劫持（ERR_ABORTED -> 扩展页）。
        page = None
        fallback = None  # 扩展起始页/空白页：没有普通标签页时复用它导航，避免新建页被扩展劫持
        for ctx in self.context.contexts if hasattr(self.context, "contexts") else [self.context]:
            for p in ctx.pages:
                try:
                    url = p.url or ""
                except Exception:
                    continue
                if url.startswith("devtools://"):
                    continue
                if url.startswith("chrome-extension://") or url in ("about:blank", ""):
                    fallback = fallback or p
                    continue
                page = p
                break
            if page:
                break
        if not page:
            page = fallback or await self.context.new_page()
        self.page = page
        self.page.set_default_timeout(self.config.timeout)
        return self.page

    @property
    def cdp_url(self) -> str:
        """当前连接的 CDP 地址（多店铺切换端口时用于判断是否需要重连）"""
        return getattr(self, "_cdp_url", "")

    async def reconnect_cdp(self, cdp_url: str) -> Page:
        """断开旧连接并按新地址重连紫鸟（多店铺全量同步切换窗口）"""
        if cdp_url and cdp_url == self.cdp_url and self.page and not self.page.is_closed():
            return self.page
        await self.close()
        return await self.connect_cdp(cdp_url)

    async def switch_window(self, title_keyword: str) -> Page:
        """在同一 CDP 连接内按窗口标题切换到目标店铺窗口（紫鸟多店铺共用一个端口）

        紫鸟固定 9222 端口启动时，所有店铺都是该浏览器实例内的窗口（context/page）。
        通过标题包含店铺名匹配；未命中时回退到当前 page。

        Args:
            title_keyword: 窗口标题关键字（如 "Easyplay"）

        Returns:
            匹配到的 Page，未匹配返回当前 page
        """
        if not title_keyword:
            return self.page
        keyword = title_keyword.replace(" ", "").lower()
        try:
            for ctx in self.context.contexts if hasattr(self.context, "contexts") else [self.context]:
                for pg in ctx.pages:
                    try:
                        title = (await pg.title()).replace(" ", "").lower()
                    except Exception:
                        continue
                    if keyword in title:
                        self.page = pg
                        print(f"[窗口] 已切换到: {await pg.title()} ({pg.url[:80]})")
                        return pg
        except Exception as e:
            print(f"[窗口] 切换窗口失败（回退当前页）: {e}")
        print(f"[窗口] 未找到标题含 {title_keyword!r} 的窗口，使用当前页")
        return self.page

    async def new_page(self) -> Page:
        """创建新标签页"""
        pg = await self.context.new_page()
        self._created_pages.append(pg)
        pg.set_default_timeout(self.config.timeout)
        return pg

    async def wait(self, seconds: float = 1.0):
        """等待指定秒数"""
        await asyncio.sleep(seconds)

    async def screenshot(self, name: str):
        """截图（调试用）"""
        os.makedirs("debug_screenshots", exist_ok=True)
        path = f"debug_screenshots/{name}.png"
        await self.page.screenshot(path=path, full_page=True)

    async def close(self):
        """关闭浏览器连接

        安全策略：
        - CDP 连接模式（紫鸟浏览器）：只关闭本工具创建的标签页并断开 Playwright 驱动，
          绝不关闭用户已有的浏览器/标签页。
        - 自启动模式：正常关闭上下文与浏览器。
        """
        if self._cdp:
            # 保留所有标签页（含用户完成登录的页面），仅断开连接。
            # 关闭标签页会导致紫鸟店铺浏览器整体退出，登录态虽已保存但窗口关闭。
            self._created_pages = []
            print("[关闭] CDP 连接已断开（保留全部标签页，浏览器保持打开）")
            if self.playwright:
                await self.playwright.stop()
            return

        if self.context:
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()
