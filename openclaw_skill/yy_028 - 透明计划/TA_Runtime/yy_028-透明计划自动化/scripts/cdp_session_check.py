"""CDP 会话检查：连接已有浏览器，注入 .env Cookie，打开领星 UPC 页确认登录态

用法：
    python scripts/cdp_session_check.py [--port 9222]
"""

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright

ENV_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def load_cookie() -> str:
    """读取 AK_FULL_COOKIE：优先环境变量，其次 .env 文件"""
    cookie = os.environ.get("AK_FULL_COOKIE", "")
    if cookie:
        return cookie
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("AK_FULL_COOKIE="):
                    return line.partition("=")[2].strip().strip("'").strip('"')
    return ""


def parse_cookies(cookie_header: str) -> list:
    """把 Cookie 头拆成 Playwright cookies（domain 覆盖领星）"""
    result = []
    for pair in cookie_header.split(";"):
        if "=" not in pair:
            continue
        name, value = pair.strip().split("=", 1)
        if name:
            result.append({
                "name": name,
                "value": value,
                "domain": ".huizhixin.lingxing.com",
                "path": "/",
            })
    return result


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9222)
    parser.add_argument("--url", default="https://huizhixin.lingxing.com/erp/upcManage")
    args = parser.parse_args()

    cookie = load_cookie()
    if not cookie:
        print("[错误] 未找到 AK_FULL_COOKIE（.env 或环境变量）")
        return 1

    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{args.port}")
        context = browser.contexts[0]
        await context.add_cookies(parse_cookies(cookie))
        page = await context.new_page()
        await page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(4)

        body = await page.evaluate("document.body ? document.body.innerText : ''")
        print("URL:", page.url)
        print("body 长度:", len(body))
        for keyword in ("未使用", "重置", "首页", "请输入账号", "登录", "无权限"):
            print(f"  含[{keyword}]:", keyword in body)

        cookies = await context.cookies("https://huizhixin.lingxing.com")
        names = sorted({c["name"] for c in cookies})
        print("领星 cookies:", names)
        has_auth = any(n in names for n in ("auth-token", "authToken", "token"))
        print("登录态:", "OK" if has_auth else "NO AUTH")

        await page.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "session_check.png"), full_page=False)
        await page.close()
        return 0 if has_auth else 2
    finally:
        await pw.stop()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
