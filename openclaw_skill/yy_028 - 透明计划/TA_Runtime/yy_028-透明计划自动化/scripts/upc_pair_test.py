"""正式配对测试：写入 UPC 备注 + 回读验证

对指定 UPC 调用 editRemarkInfo 写入 ASIN 备注，然后用 getList 回读确认。
读取 .env 中的 AK_FULL_COOKIE。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.upc_verify_api import load_cookie, build_headers
import requests


BASE_LIST = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
BASE_EDIT = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/editRemarkInfo"


def get_upc_item(headers: dict, upc: str) -> dict | None:
    """按 UPC 精确查询"""
    params = {
        "offset": 0, "length": 20, "search_code": upc, "search_date_type": 1,
        "sort_field": "gmt_create", "sort_type": "desc",
        "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
    }
    data = requests.get(BASE_LIST, params=params, headers=headers, timeout=20).json()
    items = (data.get("data") or {}).get("list") or []
    return next((i for i in items if i.get("commodity_code") == upc), None)


def write_remark(headers: dict, upc_id: int, remark: str) -> dict:
    """调用 editRemarkInfo 写入备注"""
    payload = {
        "id": upc_id,
        "remark": remark,
        "req_time_sequence": "/api/module/listingPublish/upc.manager/editRemarkInfo$$1",
    }
    r = requests.post(BASE_EDIT, json=payload, headers=headers, timeout=20)
    try:
        return r.json()
    except Exception:
        return {"raw": r.text}


def main() -> int:
    pairs = [
        ("730198720076", "B0FR99SCSP"),
        ("730198720069", "B0GXVTYSKJ"),
    ]

    cookie = load_cookie()
    if not cookie:
        print("未找到 Cookie，请填写 .env")
        return 1
    headers = build_headers(cookie)

    print(f"[测试] 共 {len(pairs)} 对 UPC→ASIN\n")
    results = []
    for upc, asin in pairs:
        print(f"===== {upc} -> {asin} =====")

        # 1. 读取当前状态
        item = get_upc_item(headers, upc)
        if not item:
            print(f"  [查询] ❌ 未查到 UPC {upc}")
            results.append(False)
            continue
        upc_id = item.get("id")
        print(f"  [查询] id={upc_id} 状态={item.get('is_used_desc')} 当前备注={item.get('remark')!r}")

        # 2. 写入备注
        resp = write_remark(headers, upc_id, asin)
        code = resp.get("code")
        print(f"  [写入] editRemarkInfo code={code} msg={str(resp.get('msg'))[:80]}")
        if str(code) not in ("0", "1"):
            print(f"  [写入] ❌ 接口返回异常: {resp}")
            results.append(False)
            continue

        # 3. 回读验证
        item2 = get_upc_item(headers, upc)
        remark2 = str(item2.get("remark") or "").strip() if item2 else ""
        status2 = item2.get("is_used_desc") if item2 else "?"
        ok = remark2 == asin
        results.append(ok)
        mark = "✅ 配对成功" if ok else "❌ 备注未生效"
        print(f"  [验证] 回读备注={remark2!r} 状态={status2} -> {mark}")

    ok_n = sum(results)
    print(f"\n{'='*50}")
    print(f"测试结果: {ok_n}/{len(pairs)} 成功")
    print("=" * 50)
    return 0 if ok_n == len(pairs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
