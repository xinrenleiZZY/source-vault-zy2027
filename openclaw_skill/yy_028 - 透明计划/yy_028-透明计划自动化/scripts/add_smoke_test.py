"""Smoke test for Module A data part (no upload/import):
fetch listing, pair/reuse UPC, generate onboarding xlsm + import xlsx.

Usage:
    python scripts/add_smoke_test.py B0GXVTYSKJ,B0FR99SCSP [--port 18800]
"""

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright

from core.browser import BrowserManager
from modules.add_transparency import AddTransparencyModule
from config.store_mapping import get_store_info
from utils.excel_util import create_onboarding_excel, create_import_excel, generate_onboarding_filename, generate_import_filename


async def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser()
    parser.add_argument("asins", nargs="?", default="B0GXVTYSKJ,B0FR99SCSP")
    parser.add_argument("--port", type=int, default=18800)
    args = parser.parse_args()
    asins = [a.strip() for a in args.asins.split(",") if a.strip()]

    browser = BrowserManager()
    try:
        await browser.connect_cdp(f"http://127.0.0.1:{args.port}")
        module = AddTransparencyModule(browser)

        by_store = {}
        for asin in asins:
            info = await module.fetch_listing_info(asin)
            upc = await module.pair_upc(asin, info.get("store_name", ""))
            if not upc:
                print(f"[SKIP] {asin}: no UPC")
                continue
            info["gtin"] = upc
            store = info.get("store_name") or ""
            by_store.setdefault(store, []).append(info)
            print(f"[OK] {asin} -> UPC {upc} | store={store} | brand={info.get('brand')} | title={info.get('title')[:60]}")

        for store, products in by_store.items():
            store_info = get_store_info(store)
            if not store_info:
                print(f"[WARN] store {store} not in mapping")
                continue
            brand = store_info["brand"]
            onboarding = []
            for p in products:
                onboarding.append({
                    "asin": p["asin"], "gtin": p["gtin"],
                    "product-title": p.get("title", ""),
                    "brand-name": p.get("brand") or brand,
                    "sku": p.get("msku", ""), "fnsku": p.get("fnsku", ""),
                })
            f1 = generate_onboarding_filename(store)
            create_onboarding_excel(onboarding, f1, brand)

            imp = []
            for p in products:
                imp.append({
                    "asin": p["asin"], "gtin": p["gtin"], "title": p.get("title", ""),
                    "brand": p.get("brand") or brand, "msku": p.get("msku", ""),
                    "fnsku": p.get("fnsku", ""), "account": store_info["lingxing_account"],
                    "status": "Enrolled", "label_type": "Label4",
                })
            f2 = generate_import_filename(store)
            create_import_excel(imp, f2, store_info["lingxing_account"])
            print(f"[GEN] {f1}")
            print(f"[GEN] {f2}")

        print("\n[SMOKE] done")
        return 0
    finally:
        await browser.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
