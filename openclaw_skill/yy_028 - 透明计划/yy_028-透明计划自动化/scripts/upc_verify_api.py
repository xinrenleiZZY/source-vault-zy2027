"""UPC 配对结果回读验证（纯 API，无需浏览器）

通过领星 getList 接口按 UPC 精确查询，验证备注是否等于对应 ASIN。
认证读取项目 .env 的 AK_FULL_COOKIE（auto_login 登录保障后会自动刷新），
环境变量 AK_FULL_COOKIE 仅作兜底。

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_verify_api.py
    python scripts/upc_verify_api.py 730198720076=B0FR99SCSP,730198720069=B0GXVTYSKJ
"""

import os
import re
import sys
import requests


DEFAULT_PAIRS = [
    ("730198720076", "B0FR99SCSP"),
    ("730198720069", "B0GXVTYSKJ"),
]

BASE = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"

# .env 文件路径（项目根目录）
ENV_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def load_cookie() -> str:
    """读取 Cookie：优先项目 .env 文件，其次环境变量 AK_FULL_COOKIE

    说明：.env 由 auto_login（ensure_lx_browser_ready 登录保障）在每次登录后自动刷新，
    是登录态的权威来源；环境变量只是兜底。若环境变量优先，进程启动时注入的旧 Cookie
    快照会盖住刚刷新的 .env，导致领星接口返回 8003。
    """
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                if key.strip() == "AK_FULL_COOKIE":
                    cookie = value.strip().strip("'").strip('"')
                    if cookie:
                        return cookie
                    break
    return os.environ.get("AK_FULL_COOKIE", "")


def _cookie_value(cookie: str, key: str, default: str = "") -> str:
    """从 cookie 字符串中按 `;` 分段取指定键的值（键名精确匹配）"""
    for part in cookie.split(";"):
        name, _, value = part.strip().partition("=")
        if name.strip() == key:
            return value.strip()
    return default


def _extract_token(cookie: str) -> str:
    """提取 auth-token：依次尝试 authToken / auth-token / token 三个键"""
    for key in ("authToken", "auth-token", "token"):
        tok = _cookie_value(cookie, key)
        if tok:
            return tok.replace("%2F", "/").replace("%2B", "+")
    return ""


def build_headers(cookie: str) -> dict:
    """构造领星内部接口请求头（与 upc_edit_remark.py 一致）

    身份字段（x-ak-uid / x-ak-company-id / x-ak-zid）从 Cookie 动态解析，
    避免换账号（如虚拟机登录其他账号）后身份头与 Cookie 不匹配导致 8003。
    """
    return {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": "https://huizhixin.lingxing.com",
        "auth-token": _extract_token(cookie),
        "x-ak-company-id": _cookie_value(cookie, "company_id", "90136117059997696"),
        "x-ak-env-key": "huizhixin",
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-uid": _cookie_value(cookie, "uid", "11054904"),
        "x-ak-version": "3.8.9.3.0.005",
        "x-ak-zid": _cookie_value(cookie, "zid", "1"),
        "referer": "https://huizhixin.lingxing.com/erp/upcManage",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        "Cookie": cookie,
    }


def get_upc_item(headers: dict, upc: str) -> dict | None:
    """按 UPC 精确查询，返回该 UPC 条目"""
    offset = 0
    while offset < 2000:
        params = {
            "offset": offset, "length": 100, "search_code": upc, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        data = requests.get(BASE, params=params, headers=headers, timeout=20).json()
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
    for pair in args:
        if "=" in pair:
            upc, asin = pair.split("=", 1)
            pairs.append((upc.strip(), asin.strip()))
    if not pairs:
        pairs = DEFAULT_PAIRS

    cookie = load_cookie()
    if not cookie:
        print("未找到领星 Cookie：")
        print("  方式1：在项目根目录 .env 中填写  AK_FULL_COOKIE='你的Cookie'（推荐）")
        print("  方式2：设置环境变量  $env:AK_FULL_COOKIE='你的Cookie'")
        print("获取方式：登录领星后，在浏览器开发者工具 Network 中复制任意请求的 Cookie 头")
        return 1

    headers = build_headers(cookie)
    print(f"[验证] 共 {len(pairs)} 个 UPC\n")
    results = []
    for upc, asin in pairs:
        item = get_upc_item(headers, upc)
        if not item:
            print(f"[{upc}] ❌ 接口未查到该 UPC")
            results.append(False)
            continue
        remark = str(item.get("remark") or "").strip()
        status = item.get("is_used_desc")
        match = remark == asin
        results.append(match)
        mark = "✅ 配对成功" if match else "❌ 不匹配"
        print(f"[{upc}] 备注={remark!r} 状态={status} 期望={asin} -> {mark}")

    ok = sum(results)
    print(f"\n{'='*50}")
    print(f"验证结果: {ok}/{len(pairs)} 成功")
    print("=" * 50)
    return 0 if ok == len(pairs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
