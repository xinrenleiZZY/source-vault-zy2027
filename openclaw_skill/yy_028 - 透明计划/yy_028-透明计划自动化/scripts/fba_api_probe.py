"""探测领星 FBA 库存查询接口（只读查询，不修改数据）

FBA 库存表通常含 ASIN/品牌/标题/SKU/FNSKU，可作为 Listing 数据源。

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/fba_api_probe.py [ASIN]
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
        "/api/module/fba/fbaStock/list",
        "/api/module/fba/fbaStock/fbaList",
        "/api/module/fba/fbaStock/getList",
        "/api/module/fba/stock/list",
        "/api/module/fba/stock/getList",
        "/api/module/listingPublish/fba/list",
        "/api/module/fba/fbaList",
        "/api/module/fba/listing/list",
        "/api/module/fba/asin/list",
        "/api/module/fba/fbaStock/queryList",
    ]
    get_params = {"offset": 0, "length": 20, "search_asin": asin}
    post_bodies = [
        {"page": 1, "pageSize": 20, "search": {"asin": asin}},
        {"offset": 0, "length": 20, "search_asin": asin, "req_time_sequence": "/api/module/fba/fbaStock/list$$1"},
    ]

    for path in candidates:
        # GET
        try:
            r = requests.get(base + path, params=get_params, headers=h, timeout=12)
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            if str(body.get("code")) in ("1", "0") and body.get("data"):
                print(f"[GET {path}] HTTP {r.status_code} code={body.get('code')} 有数据")
                print("   sample:", str(body["data"])[:400])
                return 0
        except Exception:
            pass
        # POST
        for payload in post_bodies:
            try:
                r = requests.post(base + path, json=payload, headers=h, timeout=12)
                body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                if str(body.get("code")) in ("1", "0") and body.get("data"):
                    print(f"[POST {path}] HTTP {r.status_code} code={body.get('code')} 有数据")
                    print("   sample:", str(body["data"])[:400])
                    return 0
            except Exception:
                pass
    print("未找到可用的 FBA/Listing 接口")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
