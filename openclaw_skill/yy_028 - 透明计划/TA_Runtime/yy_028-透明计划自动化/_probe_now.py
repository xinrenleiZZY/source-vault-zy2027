# -*- coding: utf-8 -*-
import sys, json, uuid, requests
sys.stdout.reconfigure(encoding="utf-8")
URL = "http://127.0.0.1:9515"
payload = {
    "action": "getBrowserList",
    "requestId": str(uuid.uuid4()),
    "company": "广州汇挚鑫科技",
    "username": "xiazhanggui",
    "password": "123amazonc.",
}
r = requests.post(URL, json=payload, timeout=60)
bl = r.json().get("browserList", [])
print("total:", len(bl))
for b in bl:
    print(json.dumps({
        "name": b.get("browserName"),
        "user": b.get("store_username"),
        "tags": b.get("tags"),
        "platform": b.get("platform_name"),
        "siteId": b.get("siteId"),
    }, ensure_ascii=False))
