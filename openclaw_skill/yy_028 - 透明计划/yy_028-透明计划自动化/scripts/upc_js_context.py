"""无头浏览器提取 updateRemark / upc.manager 接口的代码上下文（只读）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_js_context.py
"""

import os
import re
import sys
import time

from playwright.sync_api import sync_playwright


def parse_cookies(cookie_header: str) -> list:
    result = []
    for pair in cookie_header.split(";"):
        if "=" not in pair:
            continue
        name, value = pair.strip().split("=", 1)
        if name:
            result.append({"name": name, "value": value, "domain": ".huizhixin.lingxing.com", "path": "/"})
    return result


def show_context(text: str, needle: str, span: int = 700, limit: int = 4):
    for i, m in enumerate(re.finditer(re.escape(needle), text)):
        if i >= limit:
            break
        start = max(0, m.start() - span)
        end = min(len(text), m.end() + span)
        print(f"--- {needle} @{m.start()} ---")
        print(text[start:end])
        print()


def main() -> int:
    cookie_header = os.environ.get("AK_FULL_COOKIE", "")
    if not cookie_header:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        )
        context.add_cookies(parse_cookies(cookie_header))
        page = context.new_page()
        page.goto("https://huizhixin.lingxing.com/erp/upcManage", timeout=60000, wait_until="domcontentloaded")

        def safe_eval(expr, arg=None, default=None):
            for _ in range(40):
                try:
                    return page.evaluate(expr, arg) if arg is not None else page.evaluate(expr)
                except Exception:
                    time.sleep(1)
            return default

        try:
            page.wait_for_selector("button", timeout=40000)
        except Exception:
            pass
        time.sleep(5)

        js_urls = safe_eval(
            """() => Array.from(performance.getEntriesByType('resource'))
                .map(e => e.name).filter(n => n.includes('.js'))""",
            default=[],
        )

        needles = ("updateRemark", "upc.manager/update", "markUsed", "upc.manager/markUsed")
        print(f"全量扫描 JS: {len(js_urls)} 个")
        for url in js_urls:
            try:
                text = safe_eval(
                    """async (u) => { const r = await fetch(u); return await r.text(); }""",
                    url,
                    default="",
                )
            except Exception:
                continue
            if any(n in text for n in needles):
                print(f"\n############ 命中: {url[-90:]} (长度 {len(text)}) ############")
                show_context(text, "updateRemark", span=500, limit=3)
                show_context(text, "upc.manager", span=400, limit=3)
                show_context(text, "markUsed", span=400, limit=2)

        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
