"""有头浏览器查看 UPC 行完整结构（只读，不写数据）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_ui_inspect_row.py [UPC]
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
    upc = sys.argv[1] if len(sys.argv) > 1 else "730198720069"
    if not cookie_header:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
        )
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        )
        context.add_cookies(parse_cookies(cookie_header))
        page = context.new_page()
        page.goto("https://huizhixin.lingxing.com/erp/upcManage", timeout=60000, wait_until="domcontentloaded")

        def safe_eval(expr, arg=None, default=None):
            for _ in range(60):
                try:
                    return page.evaluate(expr, arg) if arg is not None else page.evaluate(expr)
                except Exception:
                    time.sleep(1)
            return default

        # 等待登录态 + 页面
        for _ in range(120):
            body = safe_eval("document.body ? document.body.innerText : ''", default="")
            if "erp" in page.url and ("未使用" in body or "首页" in body):
                break
            time.sleep(1)
        time.sleep(3)

        # 重置
        try:
            page.get_by_text("重置", exact=True).first.click()
            time.sleep(2)
        except Exception:
            pass

        # 搜索 UPC
        try:
            box = page.locator("input.el-input__inner:not([readonly])").first
            box.fill(upc)
            box.press("Enter")
            time.sleep(5)
            print("已搜索", upc)
        except Exception as e:
            print("搜索失败:", e)

        found = safe_eval("(u) => document.body.innerText.includes(u)", upc, default=False)
        print("页面找到 UPC:", found)

        print("\n== 行 innerText ==")
        row_text = safe_eval(
            """(u) => {
                for (const el of document.querySelectorAll('*')) {
                    if ((el.textContent||'').trim() === u) {
                        let r = el.closest('tr, .vxe-body--row, [class*="row"]');
                        return r ? r.innerText : '';
                    }
                }
                return '';
            }""",
            upc,
            default="",
        )
        print(row_text[:1500])

        print("\n== 表头列名 ==")
        headers = safe_eval(
            """() => Array.from(document.querySelectorAll('.vxe-header--column, thead th, .el-table__header th'))
                .map(el => (el.innerText||'').trim()).filter(Boolean).slice(0, 30)""",
            default=[],
        )
        print(headers)

        print("\n== 行 outerHTML（完整） ==")
        row_html = safe_eval(
            """(u) => {
                for (const el of document.querySelectorAll('*')) {
                    if ((el.textContent||'').trim() === u) {
                        let r = el.closest('tr, .vxe-body--row, [class*="row"]');
                        return r ? r.outerHTML : '';
                    }
                }
                return '';
            }""",
            upc,
            default="",
        )
        print(row_html[:3000])

        print("\n== 行内按钮/链接 ==")
        row_actions = safe_eval(
            """(u) => {
                for (const el of document.querySelectorAll('*')) {
                    if ((el.textContent||'').trim() === u) {
                        let r = el.closest('tr, .vxe-body--row, [class*="row"]');
                        if (!r) return [];
                        return Array.from(r.querySelectorAll('button, a, [class*="icon"], [class*="btn"]'))
                            .map(b => ({tag: b.tagName, text: (b.innerText||'').trim().slice(0,20), cls: String(b.className).slice(0,60)}))
                            .slice(0, 20);
                    }
                }
                return [];
            }""",
            upc,
            default=[],
        )
        for a in row_actions:
            print("  ", a)

        print("\n== 页面底部操作按钮（工具栏） ==")
        toolbar = safe_eval(
            """() => Array.from(document.querySelectorAll('button')).map(b => (b.innerText||'').trim())
                .filter(t => t && ['标记已使用','添加编码','导入','删除','重置','导出'].includes(t)).slice(0, 10)""",
            default=[],
        )
        print(toolbar)

        print("\n浏览器保持打开，人工查看后可关闭。")
        try:
            input("按回车关闭浏览器...")
        except EOFError:
            time.sleep(20)
        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
