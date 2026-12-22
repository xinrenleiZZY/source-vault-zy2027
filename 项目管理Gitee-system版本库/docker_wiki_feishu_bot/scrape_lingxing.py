"""
领星 ERP 产品查询脚本
通过 API 搜索产品，返回 sku 和 product_name。

用法:
    python scrape_lingxing.py "品名1" "品名2"
    python scrape_lingxing.py -f names.txt
    python scrape_lingxing.py

自动从 Chrome 浏览器读取登录态（需先登录领星），无需手动复制 cookie。
"""

import json
import os
import re
import sys

import requests


class LingxingUnavailableError(RuntimeError):
    """领星直连与 API 服务站全部不可用。"""


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# 监控运行在容器内，无法读取宿主机 Chrome Cookie。cookie.txt 通常是旧快照，
# 继续直连会让每个品名先等待失效登录态，再切换到 API 服务站。
# 默认直接走服务站；确需使用直连时设置 LX_USE_DIRECT=1。
USE_DIRECT = _env_bool("LX_USE_DIRECT", False)
try:
    DIRECT_TIMEOUT = max(3.0, float(os.getenv("LX_DIRECT_TIMEOUT", "10")))
except ValueError:
    DIRECT_TIMEOUT = 10.0


# ── API 服务站兜底模块（登录态由服务端维护，稳定获取；直连失败时回退） ──
_station_mod = None
try:
    import importlib.util
    _station_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "接入领星API服务站.py")
    if os.path.exists(_station_file):
        _spec = importlib.util.spec_from_file_location("lx_station", _station_file)
        _station_mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_station_mod)
except Exception as e:
    print(f"  [WARN] 加载 API 服务站模块失败: {e}")
    _station_mod = None


def parse_curl(curl_text: str) -> dict:
    url_match = re.search(r"curl\s+'([^']+)'", curl_text)
    if not url_match:
        url_match = re.search(r"curl\s+\"([^\"]+)\"", curl_text)
    if not url_match:
        raise ValueError("无法从 cURL 中提取 URL")
    url = url_match.group(1)
    headers = {}
    cookies = {}
    for m in re.finditer(r"-H\s+'([^']+)'", curl_text):
        header = m.group(1)
        if ":" in header:
            k, v = header.split(":", 1)
            k = k.strip()
            v = v.strip()
            if k.lower() == "cookie":
                for part in v.split(";"):
                    if "=" in part:
                        kk, vv = part.split("=", 1)
                        cookies[kk.strip()] = vv.strip()
            else:
                headers[k] = v
    return {"url": url, "headers": headers, "cookies": cookies}


def get_cookies_from_chrome() -> dict:
    """从 Chrome 浏览器读取领星的 cookies"""
    try:
        import browser_cookie3
        cj = browser_cookie3.chrome(domain_name="huizhixin.lingxing.com")
        cookies = {}
        for c in cj:
            cookies[c.name] = c.value
        if cookies.get("auth-token") or cookies.get("token"):
            return cookies
        return {}
    except ImportError:
        return {}
    except Exception:
        return {}


def load_config() -> dict:
    url = "https://huizhixin.lingxing.com/api/product/lists"
    headers = {
        "Content-Type": "application/json;charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "X-AK-Request-Source": "erp",
        "X-AK-Version": "3.8.9.3.0.121",
        "X-AK-Platform": "1",
        "X-AK-Language": "zh",
    }
    cookies = {}

    # 1. Chrome 浏览器
    cookie_source = None
    chrome_cookies = get_cookies_from_chrome()
    if chrome_cookies:
        cookies.update(chrome_cookies)
        cookie_source = "Chrome"

    # 2. cookie.txt 回退
    if not cookies:
        curl_path = os.path.join(os.path.dirname(__file__), "cookie.txt")
        if os.path.exists(curl_path):
            with open(curl_path, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text.startswith("curl"):
                conf = parse_curl(text)
                headers.update(conf["headers"])
                cookies.update(conf["cookies"])
                cookie_source = "cookie.txt"
            elif text:
                # 纯 cookie 字符串：key=value; key2=value2
                for part in text.split(";"):
                    if "=" in part:
                        k, v = part.split("=", 1)
                        cookies[k.strip()] = v.strip()
                cookie_source = "cookie.txt"

    # 3. 请求数据.md 回退
    if not cookies:
        md_path = os.path.join(os.path.dirname(__file__), "请求数据.md")
        if os.path.exists(md_path):
            with open(md_path, "r", encoding="utf-8") as f:
                content = f.read()
            for line in content.split("\n"):
                line = line.strip()
                m = re.match(r"^(AK-[\w-]+|X-AK-[\w-]+|auth-token): (.+)", line, re.IGNORECASE)
                if m:
                    headers[m.group(1)] = m.group(2).strip()
            m = re.search(r"^Cookie:\s*(.+)", content, re.MULTILINE)
            if m:
                for part in m.group(1).split(";"):
                    if "=" in part:
                        k, v = part.split("=", 1)
                        cookies[k.strip()] = v.strip()
                cookie_source = "请求数据.md"

    # 补全 headers
    for ck, hk in [("company_id", "X-AK-Company-Id"), ("uid", "X-AK-Uid"),
                    ("zid", "X-AK-Zid"), ("auth-token", "auth-token"),
                    ("envKey", "X-AK-Env-Key"), ("env_key", "X-AK-Env-Key")]:
        if hk not in headers and ck in cookies:
            headers[hk] = cookies[ck]

    if cookie_source and USE_DIRECT:
        print(f"从 {cookie_source} 获取到登录态")
    elif cookie_source:
        print(f"[INFO] 已发现 {cookie_source} 登录快照，但 LX_USE_DIRECT 未启用，直接使用 API 服务站")
    else:
        print("[WARN] 未找到直连登录信息，将使用 API 服务站兜底")

    return {"url": url, "headers": headers, "cookies": cookies,
            "direct_ready": bool(cookie_source and USE_DIRECT)}


def _search_product_via_station(product_name: str) -> list[dict]:
    """API 服务站兜底查询：登录态由服务端维护，稳定可用。

    返回与直连一致的格式：[{"sku", "product_name", "is_combo"}]；
    失败时抛出带真实原因的 LingxingUnavailableError，由上层统一提示。
    """
    if _station_mod is None:
        raise LingxingUnavailableError("API 服务站模块不可用")
    try:
        results = _station_mod.search_product(product_name)
        print(f"  [OK] API 服务站查询 '{product_name}' 返回 {len(results)} 条")
        return results
    except Exception as e:
        print(f"  [ERR] API 服务站查询失败: {e}")
        raise LingxingUnavailableError(f"API 服务站查询失败: {e}") from e


def search_product(config: dict, product_name: str) -> list[dict]:
    """按品名查询领星：优先直连，失败/登录过期时回退到 API 服务站。"""
    # 无直连登录态（Chrome / cookie.txt / 请求数据.md 均未找到）→ 直接走服务站兜底
    if not config.get("direct_ready", True):
        print(f"  [WARN] 无直连登录态，'{product_name}' 使用 API 服务站兜底")
        return _search_product_via_station(product_name)

    try:
        senior_search = json.dumps([
            {"name": "品名", "search_field": "product_name", "search_value": [product_name]}
        ], ensure_ascii=False)

        payload = {
            "offset": 0, "length": 50,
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

        resp = requests.post(config["url"], json=payload,
                             headers=config["headers"], cookies=config["cookies"],
                             timeout=DIRECT_TIMEOUT)
        data = resp.json()

        code = data.get("code")
        if code == -999:
            print(f"  [WARN] 直连领星登录已过期（'{product_name}'），切换 API 服务站兜底")
            return _search_product_via_station(product_name)
        if code != 1:
            print(f"  [WARN] 搜索 '{product_name}' 异常: {data.get('msg', '')}")
            return []

        return [{"sku": i.get("sku", ""), "product_name": i.get("product_name", ""),
                 "is_combo": i.get("is_combo", 0)}
                for i in data.get("list", [])]
    except Exception as e:
        print(f"  [WARN] 直连领星异常: {e}（'{product_name}'），切换 API 服务站兜底")
        return _search_product_via_station(product_name)


def main():
    config = load_config()

    names = []
    if len(sys.argv) > 1:
        if sys.argv[1] == "-f" and len(sys.argv) > 2:
            with open(sys.argv[2], "r", encoding="utf-8") as f:
                names = [line.strip() for line in f if line.strip()]
        else:
            names = sys.argv[1:]
    else:
        print("\n请输入品名（每行一个，空行结束）:")
        while True:
            line = input().strip()
            if not line:
                break
            names.append(line)

    if not names:
        print("[ERR] 未输入品名")
        return

    print(f"\n待搜索: {len(names)} 个品名\n")
    all_results = []
    for i, name in enumerate(names, 1):
        print(f"[{i}/{len(names)}] {name}")
        results = search_product(config, name)
        for r in results:
            print(f"  ✓ {r['sku']}  |  {r['product_name']}")
            all_results.append(r)
        if not results:
            print("  - 无匹配")
        print()

    s = f"共搜索 {len(names)} 个品名，获取 {len(all_results)} 条记录"
    print(f"{'='*len(s)}\n{s}\n")

    if all_results:
        print("JSON 结果:")
        print(json.dumps(all_results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
