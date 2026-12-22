"""Probe Lingxing listing API: showOnline asin filter + store mapping (read-only).

Usage:
    python scripts/listing_api_probe2.py B0GXVTYSKJ,B0FR99SCSP
"""

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.upc_verify_api import load_cookie, build_headers

SHOW_URL = "https://gw.lingxingerp.com/listing-api/api/product/showOnline"


def show_online(h, search_field, search_value):
    payload = {
        "offset": 0, "length": 50, "search_field": search_field,
        "search_value": search_value, "pvi_ids": "", "exact_search": 0,
        "sids": "", "status": "1", "is_pair": "", "fulfillment_channel_type": "",
        "global_tag_ids": "", "req_time_sequence": "/listing-api/api/product/showOnline$$1",
    }
    r = requests.post(SHOW_URL, json=payload, headers=h, timeout=30)
    return r.json()


def main() -> int:
    asins = [a.strip() for a in (sys.argv[1] if len(sys.argv) > 1 else "B0GXVTYSKJ,B0FR99SCSP").split(",") if a.strip()]
    cookie = load_cookie()
    if not cookie:
        print("cookie not found")
        return 1
    h = build_headers(cookie)
    h["referer"] = "https://huizhixin.lingxing.com/erp/listing"

    # 1) showOnline by asin search field
    for field in ("asin", "seller_sku", "local_sku", "item_name"):
        for a in asins:
            body = show_online(h, field, [a])
            data = body.get("data") or {}
            lst = data.get("list") or []
            print(f"[search_field={field}] {a}: total={data.get('total')} hits={len(lst)}")
            if lst:
                print("   keys:", sorted(lst[0].keys()))
                print("   record:", json.dumps({k: lst[0].get(k) for k in
                      ("asin", "item_name", "seller_brand", "store_id", "msku", "local_sku",
                       "local_name", "marketplace_id", "brand_id", "parent_asin",
                       "shop", "seller_name", "fnsku", "product_brand_text")},
                      ensure_ascii=False))

    # 2) probe store list endpoints
    store_candidates = [
        ("GET", "https://huizhixin.lingxing.com/api/store/list", {}),
        ("GET", "https://huizhixin.lingxing.com/api/module/store/getStoreList", {}),
        ("GET", "https://huizhixin.lingxing.com/api/store/getStoreList", {}),
        ("POST", "https://huizhixin.lingxing.com/api/store/list", {}),
        ("POST", "https://huizhixin.lingxing.com/api/module/store/getStoreList", {"page": 1, "pageSize": 50}),
        ("GET", "https://gw.lingxingerp.com/listing-api/api/store/list", {}),
        ("POST", "https://gw.lingxingerp.com/listing-api/api/store/list", {}),
    ]
    print("\n== store list probe ==")
    for method, url, payload in store_candidates:
        try:
            if method == "GET":
                r = requests.get(url, headers=h, timeout=15)
            else:
                r = requests.post(url, json=payload, headers=h, timeout=15)
            body = r.json()
            d = body.get("data") if isinstance(body, dict) else None
            if d:
                print(f"[{method} {url}] code={body.get('code')} sample={json.dumps(d, ensure_ascii=False)[:500]}")
        except Exception as e:
            print(f"[{method} {url}] fail {type(e).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
