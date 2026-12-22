"""浏览器关闭安全测试：CDP 模式只关本工具创建的页面，绝不关闭用户浏览器"""

import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

try:
    import playwright  # noqa: F401  运行时环境可能未安装 playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

if HAS_PLAYWRIGHT:
    from core.browser import BrowserManager


class _FakePage:
    def __init__(self):
        self.closed = False

    def is_closed(self):
        return self.closed

    async def close(self):
        self.closed = True


class _FakeContext:
    def __init__(self):
        self.closed = False

    async def close(self):
        self.closed = True


class _FakePlaywright:
    def __init__(self):
        self.stopped = False

    async def stop(self):
        self.stopped = True


@unittest.skipUnless(HAS_PLAYWRIGHT, "环境未安装 playwright，跳过浏览器关闭安全测试")
class TestBrowserCloseSafety(unittest.TestCase):
    def test_cdp_close_does_not_close_user_browser(self):
        """CDP 模式：不关 context（用户浏览器），只关本工具创建的页面，断开驱动"""
        mgr = BrowserManager()
        mgr._cdp = True
        page = _FakePage()
        mgr._created_pages = [page]
        context = _FakeContext()
        mgr.context = context
        playwright = _FakePlaywright()
        mgr.playwright = playwright

        import asyncio
        asyncio.run(mgr.close())

        self.assertTrue(page.closed, "应关闭本工具创建的标签页")
        self.assertFalse(context.closed, "CDP 模式绝不能关闭用户浏览器上下文")
        self.assertTrue(playwright.stopped, "应断开 Playwright 驱动")

    def test_launched_close_closes_own_context(self):
        """自启动模式：正常关闭上下文"""
        mgr = BrowserManager()
        mgr._cdp = False
        context = _FakeContext()
        mgr.context = context
        playwright = _FakePlaywright()
        mgr.playwright = playwright

        import asyncio
        asyncio.run(mgr.close())

        self.assertTrue(context.closed)
        self.assertTrue(playwright.stopped)


if __name__ == "__main__":
    unittest.main(verbosity=2)
