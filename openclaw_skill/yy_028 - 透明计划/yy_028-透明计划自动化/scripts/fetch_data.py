"""领星数据拉取 + 落盘保存（阶段一数据源）

一次性拉取两类数据并存 JSON 到 data/output（阶段一产物目录）：
  1. UPC 全量数据  -> data/output/upc_list.json
  2. Listing 全量数据 -> data/output/listing.json（含 ASIN/标题/品牌/店铺/MSKU/FNSKU）

数据来源：领星网页内部 API（需 .env 中有效的 AK_FULL_COOKIE）

用法：
    python scripts/fetch_data.py                # 拉取全部（UPC + Listing）
    python scripts/fetch_data.py --upc-only     # 只拉 UPC
    python scripts/fetch_data.py --listing-only # 只拉 Listing
    python scripts/fetch_data.py --asins B0GXVTYSKJ,B0FR99SCSP  # 只拉指定 ASIN 的 Listing
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.upc_verify_api import load_cookie, build_headers
from config.settings import OUTPUT_DIR  # 阶段一产物目录 data/output

# 接口
UPC_LIST_URL = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
LISTING_SHOW_URL = "https://gw.lingxingerp.com/listing-api/api/product/showOnline"


# ────────────────────────────────────────────────
# UPC 全量拉取
# ────────────────────────────────────────────────
def fetch_upc_all(headers: dict, max_items: int = 200000) -> list:
    """分页拉取 UPC 全量数据（注意 length 最小 20）"""
    items_all = []
    offset = 0
    while offset < max_items:
        params = {
            "offset": offset, "length": 20, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        data = requests.get(UPC_LIST_URL, params=params, headers=headers, timeout=30).json()
        if str(data.get("code")) not in ("0", "1"):
            print(f"[UPC] 接口异常: code={data.get('code')} msg={data.get('msg')}")
            break
        items = (data.get("data") or {}).get("list") or []
        items_all.extend(items)
        total = (data.get("data") or {}).get("total") or 0
        print(f"[UPC] 已拉取 {len(items_all)} / {total}")
        if len(items) < 20 or len(items_all) >= total:
            break
        offset += 20
        time.sleep(0.3)
    return items_all


# ────────────────────────────────────────────────
# Listing 全量拉取
# ────────────────────────────────────────────────
def fetch_listing_all(headers: dict, asins: list = None, max_items: int = 5000) -> list:
    """分页拉取 Listing 数据

    Args:
        asins: 仅拉取指定 ASIN（默认全量）
    """
    items_all = []
    offset = 0
    while offset < max_items:
        payload = {
            "offset": offset, "length": 50, "search_field": "asin",
            "search_value": asins if asins else "", "pvi_ids": "",
            "exact_search": 0, "sids": "", "status": "", "is_pair": "",  # status="" 全量（不再限定在售，R3）
            "fulfillment_channel_type": "", "global_tag_ids": "",
            "req_time_sequence": "/listing-api/api/product/showOnline$$1",
        }
        data = requests.post(LISTING_SHOW_URL, json=payload, headers=headers, timeout=30).json()
        if str(data.get("code")) not in ("0", "1"):
            print(f"[Listing] 接口异常: code={data.get('code')} msg={data.get('msg')}")
            break
        items = (data.get("data") or {}).get("list") or []
        items_all.extend(items)
        total = (data.get("data") or {}).get("total") or 0
        print(f"[Listing] 已拉取 {len(items_all)} / {total}")
        if len(items) < 50 or len(items_all) >= total:
            break
        offset += 50
        time.sleep(0.3)
    return items_all


# ────────────────────────────────────────────────
# 落盘
# ────────────────────────────────────────────────
def save_json(filename: str, data: dict):
    """保存 JSON 到 data/output（阶段一产物目录）"""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / filename
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[保存] {path} ({len(json.dumps(data, ensure_ascii=False))} 字符)")
    return str(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="领星数据拉取落盘")
    parser.add_argument("--upc-only", action="store_true", help="只拉 UPC")
    parser.add_argument("--listing-only", action="store_true", help="只拉 Listing")
    parser.add_argument("--asins", default="", help="只拉指定 ASIN（逗号分隔）")
    args = parser.parse_args()

    cookie = load_cookie()
    if not cookie:
        print("未找到 Cookie，请先填写 .env 的 AK_FULL_COOKIE")
        return 1
    headers = build_headers(cookie)
    headers["referer"] = "https://huizhixin.lingxing.com/erp/listing"

    fetch_upc = not args.listing_only
    fetch_listing = not args.upc_only
    asins = [a.strip() for a in args.asins.split(",") if a.strip()] if args.asins else None
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # UPC
    if fetch_upc:
        print("\n===== 拉取 UPC 全量 =====")
        upc_items = fetch_upc_all(headers)
        save_json("upc_list.json", {
            "fetched_at": timestamp,
            "total": len(upc_items),
            "items": upc_items,
        })

    # Listing
    if fetch_listing:
        print("\n===== 拉取 Listing =====")
        listing_items = fetch_listing_all(headers, asins=asins)
        save_json("listing.json", {
            "fetched_at": timestamp,
            "total": len(listing_items),
            "asins_filter": asins or [],
            "items": listing_items,
        })

    print("\n[完成] 数据落盘完毕")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
