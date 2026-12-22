# -*- coding: utf-8 -*-
"""接口库 + AI 解析 + 按名称/ID 调用 联调"""
import json
import sys

import requests

SERVER = "http://127.0.0.1:5000"

APIS = [
    {"name": "在线商品列表", "url": "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
     "method": "POST", "params": {"offset": 0, "length": 3}, "description": "线上商品查询（需Listing权限）"},
    {"name": "获取调整定价", "url": "https://gw.lingxingerp.com/listing-api/api/product/getAdjustPricing",
     "method": "POST", "params": {}, "description": "获取调整定价"},
    {"name": "商品标签", "url": "https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList",
     "method": "POST", "params": {"bindDetail": []}, "description": "ASIN→标签映射（各账号通用）"},
]


def main():
    r = requests.post(f"{SERVER}/api/user/login",
                      json={"user_id": "u_ops", "password": "test123456"}, timeout=30).json()
    h = {"X-User-Id": "u_ops", "X-User-Token": r["user_token"]}

    print("== 1. 录入接口库 ==")
    ids = {}
    for a in APIS:
        rr = requests.post(f"{SERVER}/api/api-lib/add", json=a, headers=h, timeout=30).json()
        ids[a["name"]] = rr.get("id", "")
        print(f"   {rr.get('success')} {a['name']} -> id={rr.get('id')}")

    print("\n== 2. 接口库列表 ==")
    rr = requests.get(f"{SERVER}/api/api-lib/list", headers=h, timeout=30).json()
    for a in rr.get("apis", []):
        print(f"   - {a.get('name')} [{a.get('id')}] {a.get('url')}")

    print("\n== 3. 按 api_name 调用 ==")
    rr = requests.post(f"{SERVER}/api/proxy",
                       json={"api_name": "在线商品列表", "body": {"offset": 0, "length": 3}},
                       headers=h, timeout=300).json()
    print(f"   success={rr.get('success')} total={rr.get('total')} msg={rr.get('message')}")

    print("\n== 4. 按 api_id 调用 ==")
    aid = ids.get("商品标签", "")
    if aid:
        rr = requests.post(f"{SERVER}/api/proxy",
                           json={"api_id": aid, "body": {"bindDetail": []}},
                           headers=h, timeout=300).json()
        print(f"   success={rr.get('success')} total={rr.get('total')} msg={rr.get('message')}")
    else:
        print("   无 id")

    print("\n== 5. AI 解析（DeepSeek）==")
    try:
        rr = requests.post(f"{SERVER}/api/ai/parse",
                           json={"text": "获取线上商品列表：POST https://gw.lingxingerp.com/listing-api/api/product/showOnline，参数 offset/length 分页，可选 search_field、exact_search、begin_date、end_date、global_tag_ids"},
                           headers=h, timeout=120).json()
        print(f"   success={rr.get('success')} msg={rr.get('message','')[:60]}")
        parsed = rr.get("parsed") or rr.get("api") or {}
        print(f"   name={parsed.get('name')} url={parsed.get('url')}")
        print(f"   params={json.dumps(parsed.get('params'), ensure_ascii=False)[:200]}")
    except Exception as e:
        print("   AI 解析异常:", str(e)[:200])

    return 0


if __name__ == "__main__":
    sys.exit(main())
