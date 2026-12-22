# -*- coding: utf-8 -*-
"""诊断：为什么只有 showOnline 能获取数据"""
import json
import sys

import requests

SERVER = "http://127.0.0.1:7788"


def main():
    r = requests.post(f"{SERVER}/api/user/login",
                      json={"user_id": "u_ops", "password": "test123456"}, timeout=30).json()
    h = {"X-User-Id": "u_ops", "X-User-Token": r["user_token"]}
    libs = requests.get(f"{SERVER}/api/api-lib/list", headers=h, timeout=30).json().get("apis", [])

    def call(url, body, label):
        p = requests.post(f"{SERVER}/api/proxy", json={"account": "xiazhanggui", "url": url, "body": body},
                          headers=h, timeout=300).json()
        data = p.get("data") or []
        print(f"  [{label}]")
        print(f"    success={p.get('success')} total={p.get('total')} msg={str(p.get('message'))[:60]}")
        print(f"    返回条数={len(data)}" + (f" 首条={json.dumps(data[0], ensure_ascii=False)[:120]}" if data else ""))
        return data

    print("== 1. 接口库各接口（原样参数）==")
    for a in libs:
        call(a["url"], a.get("params") or {}, a["name"])

    print("\n== 2. showOnline 获取真实商品ID后测 getAdjustPricing ==")
    data = call("https://gw.lingxingerp.com/listing-api/api/product/showOnline",
                {"offset": 0, "length": 3}, "showOnline取数")
    if data:
        pid = data[0].get("pid") or data[0].get("id") or data[0].get("product_id")
        asin = data[0].get("asin")
        print(f"  首条商品: pid={pid} asin={asin}")
        if pid:
            call("https://gw.lingxingerp.com/listing-api/api/product/getAdjustPricing",
                 {"product_id": pid}, "getAdjustPricing(product_id)")
        if asin:
            call("https://gw.lingxingerp.com/listing-api/api/product/getAdjustPricing",
                 {"asin": asin, "product_type": 1}, "getAdjustPricing(asin)")

    print("\n== 3. getRelationTagList 带业务参数 ==")
    call("https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList",
         {"gtag_ids": "", "bind_type": 1, "bind_ids": [], "bind_detail": [], "offset": 0, "length": 20},
         "getRelationTagList(gtag/bind_type)")
    call("https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList",
         {"bindDetail": [], "offset": 0, "length": 20},
         "getRelationTagList(offset/length)")

    print("\n== 4. ehartOnlineForBatch 带店铺/类型参数 ==")
    call("https://gw.lingxingerp.com/listing-api/api/product/ehartOnlineForBatch",
         {"offset": 0, "length": 5, "product_type": [1], "shop_id": []}, "ehartOnlineForBatch(shop_id)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
