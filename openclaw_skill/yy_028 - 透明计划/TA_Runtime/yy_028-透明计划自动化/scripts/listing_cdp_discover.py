"""Discover Lingxing listing API request shape via CDP browser (read-only).

Usage:
    python scripts/listing_cdp_discover.py [ASIN] [--port 18800]
"""

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("asin", nargs="?", default="B0GXVTYSKJ")
    parser.add_argument("--port", type=int, default=18800)
    args = parser.parse_args()
    asin = args.asin

    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{args.port}")
        context = browser.contexts[0]
        page = await context.new_page()

        requests_log = []

        async def on_request(req):
            url = req.url
            if ("showOnline" in url) or ("store" in url.lower() and "/api/" in url):
                entry = {"url": url, "method": req.method}
                try:
                    entry["post"] = req.post_data or ""
                except Exception:
                    entry["post"] = ""
                requests_log.append(entry)

        async def on_response(resp):
            url = resp.url
            if ("showOnline" in url) or ("store" in url.lower() and "/api/" in url):
                try:
                    body = (await resp.text())[:2500]
                except Exception:
                    body = ""
                for e in requests_log:
                    if e["url"] == resp.url and "body" not in e:
                        e["body"] = body
                        break

        page.on("request", on_request)
        page.on("response", on_response)

        print("[nav] open listing page ...")
        await page.goto("https://huizhixin.lingxing.com/erp/listing",
                        wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(10)

        print("\n== showOnline / store requests on load ==")
        for e in requests_log:
            print(f"[{e['method']}] {e['url'][:200]}")
            if e.get("post"):
                print("   POST:", e["post"][:900])
            if e.get("body"):
                print("   BODY:", e["body"][:600].replace("\n", " "))

        # Try to find the search input: click inputs until a dropdown appears
        visible_inputs = page.locator("input:visible")
        n = await visible_inputs.count()
        print(f"\nvisible inputs: {n}")
        done = False
        for i in range(n):
            inp = visible_inputs.nth(i)
            try:
                ph = (await inp.get_attribute("placeholder")) or ""
                val = await inp.input_value()
                cls = (await inp.get_attribute("class")) or ""
                editable = await inp.is_editable()
            except Exception:
                continue
            if ph in ("", None) and editable and cls and "radio" not in cls:
                print(f"try input{i}: class={cls!r} value={val!r}")
                try:
                    await inp.click(timeout=2000)
                    await asyncio.sleep(0.4)
                    await inp.fill(asin)
                    await asyncio.sleep(0.6)
                    await inp.press("Enter")
                    await asyncio.sleep(5)
                    # check new showOnline requests
                    new = [e for e in requests_log if e.get("post") and asin in e.get("post", "")]
                    if new:
                        print(f"  -> input{i} triggered search request:")
                        for e in new:
                            print(f"     [{e['method']}] {e['url'][:180]}")
                            print("     POST:", e["post"][:900])
                            if e.get("body"):
                                print("     BODY:", e["body"][:700].replace("\n", " "))
                        done = True
                        break
                    # clear for next try
                    await inp.fill("")
                except Exception as e:
                    print(f"  input{i} interaction failed: {str(e)[:100]}")
        if not done:
            print("no search request triggered via inputs")

        await page.close()
        return 0
    finally:
        await pw.stop()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
