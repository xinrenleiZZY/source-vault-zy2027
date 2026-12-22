"""无头浏览器按 UPC 搜索并定位备注编辑（只读 + 搜索交互，不保存）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_ui_search.py [UPC]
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
            if "/api/" in request.url and "upc" in request.url.lower():
                api_calls.append({"method": request.method, "url": request.url})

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
            page.wait_for_selector("input", timeout=40000)
        except Exception:
            pass
        time.sleep(4)

        # 1) 尝试在第一个可编辑文本框里填 UPC 并回车（跳过 readonly 字段）
        print("== 搜索 UPC ==")
        try:
            box = page.locator('input.el-input__inner:not([readonly])').first
            if box.count() == 0:
                box = page.locator('input.el-input__inner').first
            print("找到输入框（可编辑）")
            box.fill(target_upc)
            box.press("Enter")
            time.sleep(5)
            print("已填写并回车")
        except Exception as e:
            print("搜索失败:", e)

        print("\n== 搜索后触发的 upc 请求 ==")
        for call in api_calls[-6:]:
            print(" ", call["method"], call["url"][:220])

        print("\n== body 中目标 UPC 附近 ==")
        snippet = safe_eval(
            """(upc) => {
                const t = document.body.innerText;
                const i = t.indexOf(upc);
                if (i < 0) return '(未找到，body长度=' + t.length + ')';
                return t.slice(Math.max(0, i - 500), i + 500);
            }""",
            target_upc,
            default="(读取失败)",
        )
        print(snippet)

        print("\n== 表格统计 ==")
        stats = safe_eval(
            """() => ({
                tr: document.querySelectorAll('tr').length,
                inputs: document.querySelectorAll('input').length,
                btns: document.querySelectorAll('button').length
            })""",
            default={},
        )
        print(stats)

        print("\n== 按钮文本（前 30 去重） ==")
        btns = safe_eval(
            """() => {
                const seen = new Set(); const out = [];
                for (const b of document.querySelectorAll('button')) {
                    const t = (b.innerText || '').trim();
                    if (t && !seen.has(t)) { seen.add(t); out.push(t); }
                }
                return out.slice(0, 30);
            }""",
            default=[],
        )
        print(btns)

        print("\n== 输入框（placeholder/值/class）前 20 ==")
        inputs = safe_eval(
            """() => Array.from(document.querySelectorAll('input')).slice(0, 20).map(el => ({
                ph: el.placeholder, val: (el.value || '').slice(0, 30), cls: String(el.className).slice(0, 60)
            }))""",
            default=[],
        )
        for inp in inputs:
            print("  ", inp)

        print("\n== 含 UPC 的元素 outerHTML ==")
        hits = safe_eval(
            """(upc) => {
                const out = [];
                for (const el of document.querySelectorAll('*')) {
                    const t = (el.textContent || '').trim();
                    if (t === upc) {
                        out.push({tag: el.tagName, cls: String(el.className).slice(0, 100), html: el.outerHTML.slice(0, 900)});
                        if (out.length >= 3) break;
                    }
                }
                return out;
            }""",
            target_upc,
            default=[],
        )
        for h in hits:
            print(f"[{h['tag']}] class={h['cls']}")
            print("   ", h["html"].replace("\n", " ")[:600])

        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
