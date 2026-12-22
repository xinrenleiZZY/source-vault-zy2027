"""发现领星 Listing 页的数据接口与字段（只读）

有头/无头浏览器 + 本地代理打开 /erp/listing，抓取 API 请求与响应，
确认按 ASIN 查询品牌/标题/SKU 的接口。

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/listing_api_discover.py [ASIN]
"""

import os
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
    target_asin = sys.argv[1] if len(sys.argv) > 1 else "B0G5PQ2B48"
    proxy_url = os.environ.get("PROXY_URL", "http://127.0.0.1:7897")
    if not cookie_header:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1

    api_calls = []

    with sync_playwright() as pw:
        chrome_path = os.environ.get("CHROME_PATH", "")
        if chrome_path:
            browser = pw.chromium.launch(
                executable_path=chrome_path,
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
            )
            step_log = f"使用标准 Chrome: {chrome_path}"
        else:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            step_log = "使用默认 Chrome（有头）"
        print(step_log)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
            proxy={"server": proxy_url},
        )
        context.add_cookies(parse_cookies(cookie_header))

        def on_response(response):
            url = response.url
            if "/api/" in url and any(k in url.lower() for k in ("listing", "product", "asin", "stock", "search", "local_inventory")):
                entry = {"status": response.status, "url": url}
                try:
                    body = response.text()
                    entry["body"] = body[:1200]
                except Exception:
                    entry["body"] = ""
                api_calls.append(entry)

        context.on("response", on_response)
        page = context.new_page()
        page.goto("https://huizhixin.lingxing.com/erp/listing", timeout=60000, wait_until="domcontentloaded")
        time.sleep(8)

        print("== 页面状态 ==")
        try:
            print("URL:", page.url)
            body = page.evaluate("document.body ? document.body.innerText : ''")
            print("body 长度:", len(body), "| 含[搜索]:", "搜索" in body, "| 含[首页]:", "首页" in body)
        except Exception as e:
            print("读取失败:", e)

        print("\n== 页面加载时的相关 API 请求 ==")
        for call in api_calls[:25]:
            print(f"[{call['status']}] {call['url'][:170]}")
            if call["body"] and ("asin" in call["body"].lower() or "brand" in call["body"].lower()):
                print("    body:", call["body"][:600].replace("\n", " "))

        # 尝试在搜索框搜索 ASIN
        print(f"\n== 搜索 ASIN {target_asin} ==")
        try:
            box = page.locator("input.el-input__inner:not([readonly])").first
            box.fill(target_asin)
            box.press("Enter")
            time.sleep(5)
        except Exception as e:
            print("搜索失败:", e)

        print("== 搜索后新增 API ==")
        for call in api_calls[-10:]:
            print(f"[{call['status']}] {call['url'][:170]}")
            if call["body"]:
                print("    body:", call["body"][:700].replace("\n", " "))

        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
