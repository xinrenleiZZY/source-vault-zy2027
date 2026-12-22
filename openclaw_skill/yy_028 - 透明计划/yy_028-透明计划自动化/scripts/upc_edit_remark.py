"""通过 editRemarkInfo 接口写入 UPC 备注（真实配对）

接口（已在浏览器抓包确认）：
    POST /api/module/listingPublish/upc.manager/editRemarkInfo
    payload: {"id": <upc_id>, "remark": "<asin>", "req_time_sequence": "..."}

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_edit_remark.py UPC ASIN [UPC ASIN ...]
"""

import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.lingxing_web import find_first_unused_upc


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
        "referer": "https://huizhixin.lingxing.com/erp/upcManage",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        "Cookie": cookie,
    }


def get_upc_item(headers: dict, upc: str) -> dict | None:
    base = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
    offset = 0
    while offset < 2000:
        params = {
            "offset": offset, "length": 100, "search_code": upc, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        data = requests.get(base, params=params, headers=headers, timeout=20).json()
        d = data.get("data") or {}
        items = d.get("list") or []
        target = next((i for i in items if i.get("commodity_code") == upc), None)
        if target:
            return target
        if len(items) < 100:
            break
        offset += 100
    return None


def main() -> int:
    args = sys.argv[1:]
    pairs = []
    for i in range(0, len(args) - 1, 2):
        pairs.append((args[i], args[i + 1]))
    if not pairs:
        pairs = [("730198720076", "B0FR99SCSP"), ("730198720069", "B0GXVTYSKJ")]

    cookie = os.environ.get("AK_FULL_COOKIE", "")
    if not cookie:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1
    headers = build_headers(cookie)
    url = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/editRemarkInfo"

    for upc, asin in pairs:
        print(f"\n===== {upc} -> {asin} =====")
        item = get_upc_item(headers, upc)
        if not item:
            print("未查到该 UPC")
            continue
        upc_id = item.get("id")
        print(f"当前: id={upc_id} 备注={item.get('remark')!r} 状态={item.get('is_used_desc')}")
        payload = {
            "id": upc_id,
            "remark": asin,
            "req_time_sequence": "/api/module/listingPublish/upc.manager/editRemarkInfo$$1",
        }
        r = requests.post(url, json=payload, headers=headers, timeout=20)
        try:
            body = r.json()
            print(f"写入响应: HTTP {r.status_code} code={body.get('code')} msg={str(body.get('msg'))[:120]}")
        except Exception:
            print(f"写入响应: HTTP {r.status_code} body={r.text[:120]}")

        # 回读验证
        item2 = get_upc_item(headers, upc)
        if item2:
            ok = item2.get("remark") == asin
            print(f"验证: 备注={item2.get('remark')!r} 状态={item2.get('is_used_desc')} -> {'成功' if ok else '未生效'}")
        else:
            print("验证: 未查到")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
