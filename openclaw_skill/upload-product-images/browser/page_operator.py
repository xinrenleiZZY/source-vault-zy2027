# -*- coding: utf-8 -*-
"""
页面操作工具类
从现有项目移植，提供稳定的点击/输入/上传/等待等基础操作
"""
import os
import time
from datetime import datetime

from config import BROWSER_TIMEOUT_MS, LOG_DIR
from utils.logger import log_info, log_error


class PageOperator:
    """页面操作工具类，封装 Playwright 的常见操作"""

    def __init__(self, page):
        self.page = page
        self.page.set_default_timeout(BROWSER_TIMEOUT_MS)

    def wait_loading(self, timeout: int = 10000):
        """等待加载动画消失"""
        try:
            self.page.wait_for_selector(
                '[class*="loading"], [class*="spinner"]',
                state="hidden",
                timeout=timeout,
            )
        except Exception:
            pass

    def click(self, selector: str, timeout: int = 15000):
        """点击元素"""
        self.wait_loading()
        el = self.page.locator(selector).first
        el.wait_for(state="visible", timeout=timeout)
        try:
            el.click(force=True)
        except Exception:
            el.evaluate("el => el.click()")
        self.wait_loading()

    def fill(self, selector: str, text: str, timeout: int = 15000):
        """填写输入框"""
        el = self.page.locator(selector).first
        el.wait_for(state="visible", timeout=timeout)
        el.fill("")
        el.fill(str(text))

    def fill_and_enter(self, selector: str, text: str, timeout: int = 15000):
        """填写输入框并按回车"""
        self.fill(selector, text, timeout)
        el = self.page.locator(selector).first
        el.press("Enter")

    def upload_file(self, selector: str, file_path: str, timeout: int = 15000):
        """上传文件"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        el = self.page.locator(selector).first
        el.wait_for(state="attached", timeout=timeout)
        el.set_input_files(file_path)

    def js_click(self, element):
        """JS 注入点击（绕过事件拦截）"""
        element.evaluate("el => el.click()")

    def scroll_into_view(self, selector: str):
        """滚动到元素可见"""
        el = self.page.locator(selector).first
        el.scroll_into_view_if_needed()
        time.sleep(0.5)

    def screenshot(self, name: str) -> str | None:
        """截图保存"""
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            timestamp = datetime.now().strftime("%H%M%S")
            path = os.path.join(LOG_DIR, f"{name}_{timestamp}.png")
            self.page.screenshot(path=path)
            log_info(f"截图已保存: {path}")
            return path
        except Exception as e:
            log_error(f"截图失败: {e}")
            return None

    def wait_for_navigation(self, timeout: int = 30000):
        """等待页面导航完成"""
        try:
            self.page.wait_for_load_state("networkidle", timeout=timeout)
        except Exception:
            time.sleep(2)
