"""全量爬取领星前端 JS chunk，发现 Listing 数据接口（只读，无需浏览器）

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/listing_js_scan.py
"""

import os
import re
import sys
import time

import requests


def build_headers(cookie: str, referer: str) -> dict:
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
        "referer": referer,
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        "Cookie": cookie,
    }


def main() -> int:
    cookie = os.environ.get("AK_FULL_COOKIE", "")
    proxy = os.environ.get("PROXY_URL", "http://127.0.0.1:7897")
    if not cookie:
        print("请先设置环境变量 AK_FULL_COOKIE")
        return 1

    base = "https://huizhixin.lingxing.com"
    h = build_headers(cookie, base + "/erp/listing")
    proxies = {"https": proxy, "http": proxy}

    page = requests.get(base + "/erp/listing", headers=h, timeout=30)
    print("Listing 页 HTTP:", page.status_code)
    scripts = re.findall(r'src="([^"]+\.js[^"]*)"', page.text)
    print("JS 数量:", len(scripts))

    endpoints = set()
    seen_urls = set()
    queue = []
    for s in scripts:
        url = s if s.startswith("http") else base + s
        queue.append(url)

    fetched = 0
    while queue and fetched < 120:
        url = queue.pop(0)
        if url in seen_urls:
            continue
        seen_urls.add(url)
        try:
            js = requests.get(url, headers=h, proxies=proxies, timeout=30).text
        except Exception as e:
            print("拉取失败:", url[-80:], e)
            continue
        fetched += 1

        # 找接口
        for m in re.finditer(r'["\'](/api/[^"\']*(?:listing|asin|product|local_inventory|fba)[^"\']*)["\']', js, re.I):
            endpoints.add(m.group(1))
        for m in re.finditer(r'["\']([^"\']*(?:listing|asin|local_inventory)[A-Za-z0-9_]*/(?:list|query|search)[A-Za-z0-9_]*)["\']', js, re.I):
            endpoints.add(m.group(1))

        # 跟随动态 import
        for m in re.finditer(r'import\(["\']([^"\']+)["\']\)', js):
            chunk = m.group(1)
            chunk_url = chunk if chunk.startswith("http") else base + chunk
            if chunk_url not in seen_urls:
                queue.append(chunk_url)

        if fetched % 20 == 0:
            print(f"已抓取 {fetched} 个 JS，当前发现接口 {len(endpoints)} 个")
        time.sleep(0.05)

    print(f"\n共抓取 {fetched} 个 JS")
    print("== 候选接口 ==")
    for ep in sorted(endpoints):
        print("  ", ep)
    print("共", len(endpoints))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
