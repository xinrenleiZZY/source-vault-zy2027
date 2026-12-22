"""UPC 接口探测（只读）：
1. 扫描 UPC 列表，找出"未使用且备注空白"的 UPC
2. 扫描领星前端 JS，发现 upc.manager 相关接口（含保存/更新备注）

会话凭据通过环境变量 AK_FULL_COOKIE 传入（不落盘、不打印）。
用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_api_probe.py
"""

import os
import re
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


def find_unused_upcs(headers: dict, want: int = 3) -> list:
    base = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
    found = []
    offset = 0
    while offset < 2000 and len(found) < want:
        params = {
            "offset": offset, "length": 100, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        resp = requests.get(base, params=params, headers=headers, timeout=20)
        data = resp.json()
        items = data.get("data") or {}
        items = items.get("list") or []
        if not items:
            break
        pool = list(items)
        while pool and len(found) < want:
            upc, item = find_first_unused_upc(pool)
            if not upc:
                break
            found.append(upc)
            pool = pool[pool.index(item) + 1:]
        if len(items) < 100:
            break
        offset += 100
    return found


def discover_upc_endpoints(headers: dict, max_chunks: int = 40) -> set:
    base = "https://huizhixin.lingxing.com"
    page = requests.get(base + "/erp/upcManage", headers=headers, timeout=30).text
    scripts = re.findall(r'src="([^"]+\.js[^"]*)"', page)
    print(f"页面 JS 数量: {len(scripts)}")

    endpoints = set()
    seen_urls = set()
    js_texts = []

    def grab(js_url):
        if js_url in seen_urls:
            return ""
        seen_urls.add(js_url)
        try:
            return requests.get(js_url, headers=headers, timeout=30).text
        except Exception:
            return ""

    for s in scripts[:max_chunks]:
        url = s if s.startswith("http") else base + s
        js = grab(url)
        if js:
            js_texts.append((url, js))

    # 直接搜 upc.manager / getList / listingPublish
    for url, js in js_texts:
        for m in re.finditer(r'["\']([^"\']*upc[^"\']*)["\']', js, re.I):
            endpoints.add(m.group(1))
        for m in re.finditer(r'["\']([^"\']*listingPublish[^"\']*)["\']', js, re.I):
            endpoints.add(m.group(1))

    # 跟随动态 import 的 chunk（路径含 upc / listing / publish）
    for url, js in js_texts:
        for m in re.finditer(r'import\(["\']([^"\']+)["\']\)', js):
            chunk = m.group(1)
            if re.search(r"upc|listing|publish", chunk, re.I) and len(endpoints) < 200:
                chunk_url = chunk if chunk.startswith("http") else base + chunk
                js2 = grab(chunk_url)
                if js2:
                    for mm in re.finditer(r'["\']([^"\']*upc[^"\']*)["\']', js2, re.I):
                        endpoints.add(mm.group(1))
    return endpoints


def main() -> int:
    cookie = os.environ.get("AK_FULL_COOKIE", "")
    if not cookie:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1
    headers = build_headers(cookie)

    print("== 1) 查找未使用且备注空白的 UPC ==")
    upcs = find_unused_upcs(headers, want=3)
    print("找到:", upcs)

    print("\n== 2) 扫描前端 JS 中的 upc 接口 ==")
    endpoints = discover_upc_endpoints(headers)
    for ep in sorted(endpoints):
        print("   ", ep)
    print("共发现", len(endpoints), "个相关字符串")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
