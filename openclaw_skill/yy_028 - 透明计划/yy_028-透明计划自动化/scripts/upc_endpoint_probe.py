"""UPC 备注更新接口安全探针（只读/无副作用）

1. 从 getList 取第一个"未使用且备注空白"的 UPC 及其 id
2. 用"备注保持原值（空）"的 payload 探测候选接口——若接口存在且接受，
   不会改变任何数据；随后用 getList 复核确认无副作用
3. markUsed 类接口用无效 id 探测（不碰真实数据）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_endpoint_probe.py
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


def get_first_unused(headers: dict) -> dict | None:
    base = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
    offset = 0
    fetched = 0
    while offset < 2000:
        params = {
            "offset": offset, "length": 100, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        data = requests.get(base, params=params, headers=headers, timeout=20).json()
        d = data.get("data") or {}
        items = d.get("list") or []
        fetched += len(items)
        upc, item = find_first_unused_upc(items)
        if upc:
            return item
        if len(items) < 100:
            break
        offset += 100
    print(f"扫描 {fetched} 条未找到（code={data.get('code')} total={d.get('total')}）")
    return None


def main() -> int:
    cookie = os.environ.get("AK_FULL_COOKIE", "")
    if not cookie:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1
    headers = build_headers(cookie)

    item = get_first_unused(headers)
    if not item:
        print("未找到未使用的 UPC")
        return 1
    upc = item["commodity_code"]
    upc_id = item.get("id")
    print(f"目标 UPC: {upc} | id: {upc_id}")

    base = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager"
    candidates = [
        ("updateRemark", {"id": upc_id, "remark": ""}),          # 备注保持空，无副作用
        ("update", {"id": upc_id, "remark": ""}),
        ("saveRemark", {"id": upc_id, "remark": ""}),
        ("editRemark", {"id": upc_id, "remark": ""}),
        ("markUsed", {"id": 999999999, "remark": "PROBE"}),      # 无效 id，只探测接口存在性
    ]
    for name, payload in candidates:
        try:
            r = requests.post(f"{base}/{name}", json=payload, headers=headers, timeout=20)
            try:
                body = r.json()
                msg = f"code={body.get('code')} msg={str(body.get('msg'))[:80]}"
            except Exception:
                msg = f"HTTP {r.status_code} body={r.text[:80]}"
            print(f"[{name}] HTTP {r.status_code} | {msg}")
        except Exception as e:
            print(f"[{name}] 请求异常: {e}")

    # 复核：确认上述探测没有改变 UPC 状态/备注
    item2 = get_first_unused(headers)
    if item2:
        changed = (item2["commodity_code"] != upc
                   or str(item2.get("remark") or "") != ""
                   or item2.get("is_used_desc") != "未使用")
        print(f"\n复核: 当前第一个未使用 UPC={item2['commodity_code']} remark={item2.get('remark')!r} is_used={item2.get('is_used_desc')}")
        print("探测是否造成数据变化:", "是（需要人工确认！）" if changed else "否（无副作用）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
