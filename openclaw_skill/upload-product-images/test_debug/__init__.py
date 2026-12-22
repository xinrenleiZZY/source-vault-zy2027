# -*- coding: utf-8 -*-
"""
测试脚本通用工具：连接 CDP 并自动找到目标页面
"""
from browser.browser_engine import BrowserEngine


def find_page_by_url(cdp_url: str, keyword: str = None) -> "tuple":
    """
    连接 CDP 并找到包含 keyword 的页面
    返回 (engine, page)
    """
    engine = BrowserEngine()
    engine.connect_cdp(cdp_url=cdp_url)

    if keyword:
        # 遍历找匹配的页面
        for ctx in engine.browser.contexts:
            for p in ctx.pages:
                if keyword in (p.url or ""):
                    engine.page = p
                    engine.page.set_default_timeout(30000)
                    return engine, p

    return engine, engine.page
