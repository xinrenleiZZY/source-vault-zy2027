# -*- coding: utf-8 -*-
"""验证 scrape_lingxing 真实接口经代理调用是否正常"""
import json
import sys

import requests

SERVER = "http://127.0.0.1:7788"


def main():
    r = requests.post(f"{SERVER}/api/user/login",
                      json={"user_id": "u_ops", "password": "test123456"}, timeout=30).json()
    h = {"X-User-Id": "u_ops", "X-User-Token": r["user_token"]}

    senior_search = json.dumps([
        {"name": "品名", "search_field": "product_name", "search_value": ["数据线"]}
    ], ensure_ascii=False)
    payload = {
        "offset": 0, "length": 5,
        "search_field": "product_name", "search_field_time": "create_time",
        "sort_field": "create_time", "sort_type": "desc",
        "product_type": [1, 2],
        "is_combo": "", "status": [], "open_status": "", "is_aux": 0,
        "is_have_pic": "", "is_matched_alibaba": "", "is_matched_listing": "",
        "cg_opt_uid": [], "product_creator_uid": [], "product_developer_uid": [],
        "permission_uid": [], "supplier_id": [], "attribute": [],
        "cg_package": "",
        "cg_price": {"left": "", "right": "", "symbol": "gt"},
        "cg_product_gross_weight": {"left": "", "right": "", "symbol": "gt"},
        "cg_transport_costs": {"left": "", "right": "", "symbol": "gt", "country_code": "US"},
        "gtag_ids": "", "selected_product_ids": "", "single_product_id": [],
        "relation_aux": "",
        "senior_search_list": senior_search,
        "req_time_sequence": "/api/product/lists$$4",
    }
    for un in ("xiazhanggui", "amazon-cg-LX"):
        p = requests.post(f"{SERVER}/api/proxy",
                          json={"account": un,
                                "url": "https://huizhixin.lingxing.com/api/product/lists",
                                "body": payload},
                          headers=h, timeout=300).json()
        data = p.get("data") or []
        print(f"[{un}] success={p.get('success')} total={p.get('total')} 条数={len(data)}")
        for it in data[:3]:
            print(f"   ✓ {it.get('sku')} | {it.get('product_name')}")
        if not p.get("success"):
            print(f"   msg={str(p.get('message'))[:80]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
