"""Probe UPC getList search params (read-only): find binding by ASIN remark.

Usage:
    python scripts/upc_remark_search_probe.py B0GXVTYSKJ B0FR99SCSP
"""

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.upc_verify_api import load_cookie, build_headers

BASE = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"


def main() -> int:
    asins = sys.argv[1:] or ["B0GXVTYSKJ", "B0FR99SCSP"]
    h = build_headers(load_cookie())

    # try remark-related search params
    for a in asins:
        for key in ("search_remark", "remark", "search_keyword", "keyword"):
            params = {
                "offset": 0, "length": 50, "search_date_type": 1,
                "sort_field": "gmt_create", "sort_type": "desc",
                "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
                key: a,
            }
            try:
                body = requests.get(BASE, params=params, headers=h, timeout=20).json()
                d = body.get("data") or {}
                lst = d.get("list") or []
                hits = [x for x in lst if x.get("remark") == a]
                print(f"[{key}={a}] total={d.get('total')} list={len(lst)} remark_hits={len(hits)}")
                if hits:
                    print("   ", {k: hits[0].get(k) for k in ("id", "commodity_code", "remark", "is_used_desc")})
            except Exception as e:
                print(f"[{key}={a}] fail {type(e).__name__}")

    # fallback: scan all pages and match remark
    print("\n== full scan by remark ==")
    for a in asins:
        found = None
        offset = 0
        while offset < 2000:
            params = {
                "offset": offset, "length": 100, "search_date_type": 1,
                "sort_field": "gmt_create", "sort_type": "desc",
                "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
            }
            body = requests.get(BASE, params=params, headers=h, timeout=20).json()
            d = body.get("data") or {}
            lst = d.get("list") or []
            for x in lst:
                if x.get("remark") == a:
                    found = x
                    break
            if found or len(lst) < 100:
                break
            offset += 100
        if found:
            print(f"{a}: {found.get('commodity_code')} (id={found.get('id')} used={found.get('is_used_desc')})")
        else:
            print(f"{a}: no binding found")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
