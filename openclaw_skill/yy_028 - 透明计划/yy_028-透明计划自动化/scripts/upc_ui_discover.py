"""无头浏览器发现 UPC 管理页（只读 + 轻量交互探测）

用系统 Chrome（headless）+ 注入会话 Cookie 打开领星 UPC 管理页：
1. 抓取页面加载时调用的 /api 请求（含 getList）
2. 检查登录态、导出表格行 DOM（定位备注输入与保存按钮）

会话凭据从环境变量 AK_FULL_COOKIE 读取（不落盘）。
用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_ui_discover.py
"""

import os
import sys
import time

from playwright.sync_api import sync_playwright


def parse_cookies(cookie_header: str) -> list:
    """把 Cookie 头解析为 Playwright add_cookies 需要的格式"""
    result = []
    for pair in cookie_header.split(";"):
        if "=" not in pair:
            continue
        name, value = pair.strip().split("=", 1)
        if not name:
            continue
        result.append({
            "name": name,
            "value": value,
            "domain": ".huizhixin.lingxing.com",
            "path": "/",
        })
    return result


def main() -> int:
    cookie_header = os.environ.get("AK_FULL_COOKIE", "")
    if not cookie_header:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1

    api_calls = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
        )
        context = browser.new_context(
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        )
        context.add_cookies(parse_cookies(cookie_header))

        def on_request(request):
            url = request.url
            if "/api/" in url:
                entry = {"method": request.method, "url": url}
                if request.method in ("POST", "PUT"):
                    try:
                        entry["post_data"] = (request.post_data or "")[:500]
                    except Exception:
                        pass
                api_calls.append(entry)

        context.on("request", on_request)

        page = context.new_page()
        page.goto("https://huizhixin.lingxing.com/erp/upcManage", timeout=60000, wait_until="domcontentloaded")
        time.sleep(6)

        print("== 登录态 ==")
        print("URL:", page.url)
        print("标题:", page.title())
        body_text = page.evaluate("document.body ? document.body.innerText : ''")
        for kw in ("未使用", "重置", "UPC", "登录", "首页"):
            print(f"  包含[{kw}]:", kw in body_text)

        print("\n== 页面加载时的 /api 请求 ==")
        for call in api_calls[:30]:
            print(" ", call["method"], call["url"])
            if call.get("post_data"):
                print("     POST:", call["post_data"])

        print("\n== 表格行 DOM（前 3 行结构） ==")
        rows_html = page.evaluate(
            """() => {
                const rows = document.querySelectorAll('table tbody tr, .vxe-table--body tr');
                const out = [];
                for (let i = 0; i < Math.min(rows.length, 3); i++) {
                    out.push(rows[i].outerHTML.slice(0, 1200));
                }
                return out;
            }"""
        )
        for i, html in enumerate(rows_html):
            print(f"--- 行{i} ---")
            print(html)

        print("\n== 页面 input 元素（前 10 个） ==")
        inputs = page.evaluate(
            """() => Array.from(document.querySelectorAll('input')).slice(0, 10).map(el => ({
                placeholder: el.placeholder, type: el.type, value: el.value,
                cls: el.className
            }))"""
        )
        for inp in inputs:
            print("  ", inp)

        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
