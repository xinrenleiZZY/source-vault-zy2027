"""Check transparency.amazon.com upload page state via CDP (read-only).

Usage:
    python scripts/transparency_check.py [--port 18800]
"""

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright


UPLOAD_URL = "https://transparency.amazon.com/v2/products/enrollment/upload"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18800)
    args = parser.parse_args()

    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{args.port}")
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=90000)
        await asyncio.sleep(6)

        print("URL:", page.url)
        print("TITLE:", await page.title())
        body = await page.evaluate("document.body ? document.body.innerText : ''")
        print("BODY[:800]:", body[:800].replace("\n", " | "))

        for kw in ("Sign in", "sign in", "登录", "Upload", "upload", "Job history", "enrollment"):
            print(f"  含[{kw}]:", kw.lower() in body.lower())

        # upload button presence (user-provided selectors)
        js = (
            'document.querySelector("#root > main > section > kat-table > kat-table-body '
            '> kat-table-row > kat-table-cell:nth-child(2) > div > kat-file-upload") '
            '? "found" : "not found"'
        )
        try:
            print("upload kat-file-upload:", await page.evaluate(js))
        except Exception as e:
            print("upload selector eval fail:", e)
        try:
            n = await page.locator('xpath=//*[@id="select-file"]//button').count()
            print("xpath #select-file button count:", n)
        except Exception as e:
            print("xpath fail:", e)

        shot = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "transparency_check.png")
        await page.screenshot(path=shot, full_page=False)
        await page.close()
        return 0
    finally:
        await pw.stop()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
