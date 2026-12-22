"""探测领星 Listing 查询接口（只读查询，不修改数据）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/listing_api_probe.py [ASIN]
"""

import os
import sys

import requests


def build_headers(cookie: str) -> dict:
    tok = cookie.split("authToken=")[1].split(";")[0].replace("%2F", "/").replace("%2B", "+")
    return {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": "https://huizhixin.lingxing.com",
        "auth-token": tok,
        "x-ak-company-id": "90136117059997696",
        "x-ak-env-key": "huizhixin",
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-uid": "11054904",
        "x-ak-version": "3.8.9.3.0.005",
        "x-ak-zid": "1",
        "referer": "https://huizhixin.lingxing.com/erp/listing",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        "Cookie": cookie,
    }


def main() -> int:
    cookie = os.environ.get("AK_FULL_COOKIE", "")
    asin = sys.argv[1] if len(sys.argv) > 1 else "B0G5PQ2B48"
    if not cookie:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1
    h = build_headers(cookie)
    base = "https://huizhixin.lingxing.com"

    candidates = [
        "/api/module/listing/listingList",
        "/api/module/listing/list",
        "/api/module/listing/getList",
        "/api/module/listing/queryList",
        "/api/module/listing/searchList",
        "/api/module/listingPublish/listing/list",
        "/api/module/listingPublish/asinList",
        "/api/module/listingPublish/getAsinList",
        "/api/module/listing/local/list",
        "/api/module/listingLocal/getList",
        "/api/module/listing/asin/query",
        "/api/listing/list",
    ]
    payloads = [
        {"page": 1, "pageSize": 20, "search": {"asin": asin}},
        {"offset": 0, "length": 20, "search_asin": asin, "req_time_sequence": "/api/module/listing/listingList$$1"},
        {"offset": 0, "length": 20, "search": {"asin": asin}},
        {"asin": asin, "offset": 0, "length": 20},
    ]

    for path in candidates:
        for payload in payloads:
            try:
                r = requests.post(base + path, json=payload, headers=h, timeout=15)
                try:
                    body = r.json()
                except Exception:
                    body = {"raw": r.text[:80]}
                code = body.get("code")
                data = body.get("data")
                has_data = bool(data)
                sample = str(data)[:120] if data else str(body.get("msg", ""))[:60]
                print(f"[{path}] HTTP {r.status_code} code={code} data={has_data}")
                if has_data:
                    print("   sample:", sample)
                    return 0
            except Exception as e:
                print(f"[{path}] 异常: {type(e).__name__}")
    print("未找到可用的 Listing 接口")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
