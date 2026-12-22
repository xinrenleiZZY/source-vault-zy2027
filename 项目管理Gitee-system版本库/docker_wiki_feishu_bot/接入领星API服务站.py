import json
import os
import threading
import time

import requests

SERVER = "http://192.168.40.194:7788"

# ── 瞬时网络错误（TUN 劫持 / 抖动）重试策略 ──
MAX_NETWORK_RETRIES = 3      # 请求失败重试次数
NETWORK_RETRY_DELAY = 1.5    # 重试间隔（秒）
try:
    PROXY_TIMEOUT = max(15, int(os.getenv("LX_PROXY_TIMEOUT", "90")))
except ValueError:
    PROXY_TIMEOUT = 90
try:
    ACCOUNT_FAILURE_COOLDOWN = max(
        0, int(os.getenv("LX_ACCOUNT_FAILURE_COOLDOWN", "300"))
    )
except ValueError:
    ACCOUNT_FAILURE_COOLDOWN = 300

_TRANSIENT_ERRORS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)


def _request_with_retry(func, *args, **kwargs):
    """执行请求函数，瞬时网络错误时自动重试。

    防止 193 本机 Clash TUN 劫持导致偶发连接被断开（RemoteDisconnected）
    而误报"领星查询失败"。失败时重试 MAX_NETWORK_RETRIES 次。
    """
    last_err = None
    for attempt in range(1, MAX_NETWORK_RETRIES + 1):
        try:
            return func(*args, **kwargs)
        except _TRANSIENT_ERRORS as e:
            last_err = e
            if attempt < MAX_NETWORK_RETRIES:
                print(f"  [WARN] 网络请求失败，重试 {attempt}/{MAX_NETWORK_RETRIES}: {e}")
                time.sleep(NETWORK_RETRY_DELAY * attempt)
    raise last_err

# ── ① API 服务站账号（采购品名同步系统） ──
STATION_USER = "purchase_name_sync"
STATION_PASS = "sync123456"

# ── ② 领星账号（绑定在 API 服务站，只需绑定一次） ──
LX_USERNAME = "amazon-cg-LX"
LX_PASSWORD = "Dxo8Nn30d0123"

# ── 查询账号优先级（第一个为首选，失败后自动尝试后续账号） ──
# 默认优先 amazon-cg-LX，失败后使用 xiazhanggui。
# 可通过 LX_QUERY_ACCOUNTS 环境变量覆盖，例如：
#   LX_QUERY_ACCOUNTS=xiazhanggui,amazon-cg-LX
DEFAULT_QUERY_ACCOUNTS = ("amazon-cg-LX", "xiazhanggui")


def _query_accounts() -> tuple[str, ...]:
    raw = os.getenv("LX_QUERY_ACCOUNTS", "").strip()
    configured = raw or ",".join(DEFAULT_QUERY_ACCOUNTS)
    # 去空、去重，同时保持配置顺序
    return tuple(dict.fromkeys(
        item.strip() for item in configured.split(",") if item.strip()
    ))


QUERY_ACCOUNTS = _query_accounts()

# ── 进程内缓存 ──
# 服务站 user_token 有效期 7 天，且同一 user_id 只保留一个有效 token
# （重新登录会覆盖并踢掉旧 token），没有续期接口 →
# 只能"缓存 + 失效时才重登"，且必须放在 HTTP 层覆盖所有接口。
_auth_lock = threading.Lock()      # 单飞锁：并发时只登录一次
_station_token = None              # 缓存的服务站 user_token
_lx_bound = False                  # 领星账号是否已绑定（幂等标记）
_account_cooldown_until = {}       # 失败账号 -> 暂停使用的截止时间


def _login() -> str:
    """调用 /api/user/login 获取新的 user_token（会覆盖服务端旧 token）。"""
    global _station_token
    r = _request_with_retry(requests.post, f"{SERVER}/api/user/login",
                            json={"user_id": STATION_USER, "password": STATION_PASS},
                            timeout=15).json()
    if not r.get("success"):
        raise RuntimeError(f"API 服务站登录失败: {r.get('message') or r}")
    _station_token = r["user_token"]
    return _station_token


def _headers() -> dict:
    """返回服务站请求头；缓存 token 为空时（单飞）重新登录。"""
    global _station_token
    with _auth_lock:
        tok = _station_token or _login()
    return {"X-User-Id": STATION_USER, "X-User-Token": tok}


def station_request(method: str, path: str, timeout: int = 60, **kw) -> dict:
    """所有服务站调用的统一入口。

    服务站对无效 token 返回的是 HTTP 200 + {"error": "unauthorized"}，
    所以不能只靠 raise_for_status() 判断，必须看 body。
    任意接口遇到 unauthorized → 清缓存重登一次 → 原请求重试一次。
    """
    global _station_token
    body = {}
    for attempt in (0, 1):
        r = _request_with_retry(requests.request, method, f"{SERVER}{path}",
                                headers=_headers(), timeout=timeout, **kw)
        body = r.json()
        if body.get("error") == "unauthorized" and attempt == 0:
            print("  [WARN] 服务站 user_token 失效，重新登录后重试")
            with _auth_lock:
                _station_token = None
                _login()
            continue
        return body
    return body


def bind_lx_account() -> None:
    """② 绑定领星账号（幂等：进程内只执行一次，已绑定可跳过）"""
    global _lx_bound
    if _lx_bound:
        return
    r = station_request("POST", "/api/auth/login",
                        json={"username": LX_USERNAME, "password": LX_PASSWORD},
                        timeout=600)
    if not r.get("success"):
        raise RuntimeError(f"绑定领星账号失败: {r}")
    _lx_bound = True


def _call_proxy(payload: dict, account: str = "") -> dict:
    """④ 代理调用领星接口（登录态由服务端注入）"""
    request_body = {
        "url": "https://huizhixin.lingxing.com/api/product/lists",
        "body": payload,
    }
    if account:
        # 按领星账号直连，使用服务站全局账号库中的登录态，
        # 不依赖 purchase_name_sync 当前绑定的账号。
        request_body["account"] = account
    return station_request("POST", "/api/proxy", json=request_body, timeout=PROXY_TIMEOUT)


def search_product(product_name: str) -> list[dict]:
    """③ 按品名高级搜索领星（按账号优先级自动切换兜底）。

    返回全部数据（与 scrape_lingxing.py 直连结果格式一致）：
        [{"sku": str, "product_name": str, "is_combo": int}]
    """
    senior_search_list = json.dumps([
        {"name": "品名", "search_field": "product_name", "search_value": [product_name]}
    ], ensure_ascii=False)

    # 完整参数（来自《采购品名同步系统需求接口及其参数.md》第3节）
    payload = {
        "offset": 0,
        "length": 50,
        "search_field": "product_name",
        "search_field_time": "create_time",
        "sort_field": "create_time",
        "sort_type": "desc",
        "product_type": [1, 2],
        "is_combo": "",
        "status": [],
        "open_status": "",
        "is_aux": 0,
        "is_have_pic": "",
        "is_matched_alibaba": "",
        "is_matched_listing": "",
        "cg_opt_uid": [],
        "product_creator_uid": [],
        "product_developer_uid": [],
        "permission_uid": [],
        "supplier_id": [],
        "attribute": [],
        "cg_package": "",
        "cg_price": {"left": "", "right": "", "symbol": "gt"},
        "cg_product_gross_weight": {"left": "", "right": "", "symbol": "gt"},
        "cg_transport_costs": {"left": "", "right": "", "symbol": "gt", "country_code": "US"},
        "gtag_ids": "",
        "selected_product_ids": "",
        "single_product_id": [],
        "relation_aux": "",
        "senior_search_list": senior_search_list,
        "req_time_sequence": "/api/product/lists$$4",
    }

    # ④ 按优先级调用；首个账号失败时自动切到下一个账号。
    errors = []
    now = time.time()
    accounts = [
        account for account in QUERY_ACCOUNTS
        if _account_cooldown_until.get(account, 0) <= now
    ]
    skipped = [
        account for account in QUERY_ACCOUNTS
        if _account_cooldown_until.get(account, 0) > now
    ]
    if skipped:
        print(f"  [INFO] 冷却中的领星账号: {', '.join(skipped)}")
    # 所有账号都在冷却时重新探测，避免账号已恢复但进程一直不使用。
    if not accounts:
        accounts = list(QUERY_ACCOUNTS)

    for account in accounts:
        try:
            r = _call_proxy(payload, account=account)
        except Exception as e:
            message = f"{type(e).__name__}: {e}"
            errors.append(f"{account}: {message}")
            print(f"  [WARN] 领星账号 {account} 查询异常: {message}")
            if ACCOUNT_FAILURE_COOLDOWN:
                _account_cooldown_until[account] = time.time() + ACCOUNT_FAILURE_COOLDOWN
            continue

        if r.get("success"):
            data = r.get("data") or []
            _account_cooldown_until.pop(account, None)
            print(f"  [OK] 领星账号 {account} 查询 '{product_name}' 返回 {len(data)} 条")
            return data

        message = str(r.get("message") or r.get("error") or r)
        errors.append(f"{account}: {message}")
        print(f"  [WARN] 领星账号 {account} 查询失败: {message}")
        if ACCOUNT_FAILURE_COOLDOWN:
            _account_cooldown_until[account] = time.time() + ACCOUNT_FAILURE_COOLDOWN

    details = "; ".join(errors) or "未配置查询账号"
    raise RuntimeError(f"全部领星账号查询失败: {details}")


def main():
    """独立运行入口（测试用）"""
    print("① 登录 API 服务站...")
    _headers()   # 触发一次登录并缓存 token
    print("  登录成功")

    print(f"② 领星账号优先级: {' -> '.join(QUERY_ACCOUNTS)}")

    print("③ 按品名查询...")
    product_name = "数据线"   # ← 改成你要查的品名
    results = search_product(product_name)
    print(f"success: True  total: {len(results)}")
    for it in results:
        print("  ", it.get("sku"), "|", it.get("product_name"), "| 组合产品:", it.get("is_combo"))


if __name__ == "__main__":
    main()
