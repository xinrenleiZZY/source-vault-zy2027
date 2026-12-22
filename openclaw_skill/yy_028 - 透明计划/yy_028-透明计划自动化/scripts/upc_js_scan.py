"""无头浏览器扫描 UPC 管理页实际加载的 JS，提取 upc.manager 全部接口（只读）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_js_scan.py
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
        print(f"加载的 JS 资源: {len(js_urls)}")
        for u in js_urls:
            print("  ", u[-100:])

        endpoints = set()
        for url in js_urls:
            try:
                text = safe_eval(
                    """async (u) => { const r = await fetch(u); return await r.text(); }""",
                    url,
                    default="",
                )
            except Exception as e:
                print("  拉取失败:", url[-80:], e)
                continue
            for m in re.finditer(r'upc\.manager/[A-Za-z0-9_]+', text):
                endpoints.add(m.group(0))
            for m in re.finditer(r'["\'](/api/[^"\']*upc[^"\']*)["\']', text, re.I):
                endpoints.add(m.group(1))
            for m in re.finditer(r'(markUsed|mark_used|updateRemark|setRemark|updateRemarkInfo|saveRemark|remark)[A-Za-z0-9_]*', text, re.I):
                endpoints.add(m.group(0))

        print("\n== 发现的 upc.manager 接口 ==")
        for ep in sorted(endpoints):
            print("  ", ep)
        print("共", len(endpoints))

        # 顺便看看 标记已使用 按钮触发的请求名：先点开选中行的操作？不点，只列出含 remark/used 的接口
        print("\n== 含 remark / used 的接口（可能有 update） ==")
        for ep in sorted(endpoints):
            if re.search(r"remark|used|update|save|edit", ep, re.I):
                print("  ", ep)

        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
