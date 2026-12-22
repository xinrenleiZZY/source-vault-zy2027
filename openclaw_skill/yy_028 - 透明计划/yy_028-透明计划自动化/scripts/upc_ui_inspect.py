"""无头浏览器定位 UPC 行（只读）：找到含目标 UPC 的行、备注编辑元素

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_ui_inspect.py [UPC]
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
    target_upc = sys.argv[1] if len(sys.argv) > 1 else "730198720076"
    if not cookie_header:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1

    api_calls = []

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

        def on_request(request):
            if "/api/" in request.url and ("upc" in request.url.lower() or request.method in ("POST", "PUT")):
                entry = {"method": request.method, "url": request.url}
                try:
                    if request.method in ("POST", "PUT"):
                        entry["post_data"] = (request.post_data or "")[:600]
                except Exception:
                    pass
                api_calls.append(entry)

        context.on("request", on_request)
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
            page.wait_for_selector("input, button, .el-table, .vxe-table", timeout=40000)
        except Exception:
            pass
        time.sleep(3)

        print("== 页面状态 ==")
        try:
            print("URL:", page.url)
            print("标题:", page.title())
        except Exception as e:
            print("读取 URL/标题失败:", e)

        body_text = safe_eval("document.body ? document.body.innerText : ''", default="")
        for kw in ("未使用", "重置", "登录", "首页", "UPC"):
            print(f"  包含[{kw}]:", kw in body_text)
        print("body 长度:", len(body_text))

        print("\n== 包含目标 UPC 的元素 ==")
        hits = safe_eval(
            """(upc) => {
                const out = [];
                for (const el of document.querySelectorAll('*')) {
                    const t = (el.textContent || '').trim();
                    if (t === upc) {
                        out.push({tag: el.tagName, cls: String(el.className).slice(0, 120), html: el.outerHTML.slice(0, 600)});
                        if (out.length >= 5) break;
                    }
                }
                return out;
            }""",
            target_upc,
            default=[],
        )
        for h in hits:
            print(f"[{h['tag']}] class={h['cls']}")
            print("   ", h["html"].replace("\n", " ")[:400])

        print("\n== innerText 中目标 UPC 附近内容 ==")
        snippet = safe_eval(
            """(upc) => {
                const t = document.body.innerText;
                const i = t.indexOf(upc);
                if (i < 0) return '(未找到)';
                return t.slice(Math.max(0, i - 400), i + 400);
            }""",
            target_upc,
            default="(读取失败)",
        )
        print(snippet)

        print("\n== 常见表格选择器统计 ==")
        stats = safe_eval(
            """() => ({
                tr: document.querySelectorAll('tr').length,
                elRows: document.querySelectorAll('.el-table__row').length,
                vxeRows: document.querySelectorAll('.vxe-table--body tr').length,
                inputs: document.querySelectorAll('input').length,
                btns: document.querySelectorAll('button').length
            })""",
            default={},
        )
        print(stats)

        print("\n== 页面加载后的 upc / 写请求 ==")
        for call in api_calls[-15:]:
            print(" ", call["method"], call["url"][:180])
            if call.get("post_data"):
                print("     ", call["post_data"])

        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
