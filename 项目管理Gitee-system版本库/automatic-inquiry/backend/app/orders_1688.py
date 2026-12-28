"""1688 买家订单 mtop 服务端接入。

Cookie 来自对应账户正在运行的 Chrome（经 CDP 一次性读取），mtop 请求由
Python 服务端直接发出。下单账号、Cookie、签名 token 均不写日志。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Any
from urllib.parse import unquote, urlencode, urlsplit

import httpx

from . import accounts
from .bridge import BridgeError
from .bridge_pool import bridge_for


ORDER_API = "mtop.1688.trading.dataline.service"
ORDER_API_VERSION = "1.0"
ORDER_APP_KEY = "12574478"
ORDER_SERVICE_ID = "OrderListDataLineService.buyerOrderList"
ORDER_REFERER = (
    "https://air.1688.com/app/ctf-page/trade-order-list/"
    "buyer-order-list.html"
)
ORDER_ORIGIN = "https://air.1688.com"
ORDER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/157.0.0.0 Safari/537.36"
)
ORDER_URL = "https://h5api.m.1688.com/h5/mtop.1688.trading.dataline.service/1.0/"

CHINA_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")
_ACCOUNT_LOCKS: dict[str, asyncio.Lock] = {}
_TOKEN_CACHE: dict[str, str] = {}


class Orders1688Error(RuntimeError):
    def __init__(self, message: str, *, code: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class UpstreamResponse:
    status_code: int
    payload: Any
    set_cookies: list[str]


def _account_lock(account_id: str) -> asyncio.Lock:
    lock = _ACCOUNT_LOCKS.get(account_id)
    if lock is None:
        lock = asyncio.Lock()
        _ACCOUNT_LOCKS[account_id] = lock
    return lock


def _target_host() -> str:
    return urlsplit(ORDER_URL).hostname or "h5api.m.1688.com"


def _target_path() -> str:
    return urlsplit(ORDER_URL).path or "/"


def _cookie_applies(cookie: dict[str, Any], host: str, path: str) -> bool:
    domain = str(cookie.get("domain") or "").strip().lower().lstrip(".")
    if not domain:
        return False
    if host != domain and not host.endswith("." + domain):
        return False

    expires = float(cookie.get("expires") or -1)
    if expires > 0 and expires < datetime.now(timezone.utc).timestamp():
        return False

    cookie_path = str(cookie.get("path") or "/")
    if cookie_path != "/" and path != cookie_path and not path.startswith(cookie_path + "/"):
        return False
    return True


def _request_cookies(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    host = _target_host()
    path = _target_path()
    selected = [cookie for cookie in cookies if _cookie_applies(cookie, host, path)]
    # 浏览器通常先发送更具体的路径；同名时优先 m.1688.com 的精确域。
    selected.sort(
        key=lambda item: (
            len(str(item.get("path") or "/")),
            1 if str(item.get("domain") or "").lower().lstrip(".") == host else 0,
        ),
        reverse=True,
    )
    return selected


def _token_from_cookie(cookie: dict[str, Any]) -> str:
    return _token_from_value(str(cookie.get("value") or ""))


def _token_from_value(value: str) -> str:
    return unquote(str(value or "")).split("_", 1)[0]


def _cookie_token(cookies: list[dict[str, Any]]) -> str:
    for cookie in cookies:
        if cookie.get("name") == "_m_h5_tk":
            token = _token_from_cookie(cookie)
            if token:
                return token
    return ""


def _cookie_header(cookies: list[dict[str, Any]]) -> str:
    return "; ".join(
        f"{cookie.get('name', '')}={cookie.get('value', '')}"
        for cookie in cookies
        if cookie.get("name")
    )


def _with_token_cookie(
    cookies: list[dict[str, Any]],
    cookie_value: str,
) -> list[dict[str, Any]]:
    updated = [dict(cookie) for cookie in cookies]
    found = False
    for cookie in updated:
        if cookie.get("name") == "_m_h5_tk":
            # 签名只取 token 前缀，但 Cookie 头必须保留完整的
            # ``token_expiry`` 原值；截断后 1688 会返回 TOKEN_ILLEGAL。
            cookie["value"] = cookie_value
            found = True
    if not found:
        updated.append({
            "name": "_m_h5_tk",
            "value": cookie_value,
            "domain": ".1688.com",
            "path": "/",
            "expires": -1,
            "secure": False,
            "httpOnly": False,
            "session": True,
        })
    return updated


def _token_cookie_from_set_cookie(set_cookies: list[str]) -> str:
    for line in set_cookies:
        first = str(line or "").split(";", 1)[0]
        name, sep, value = first.partition("=")
        if sep and name.strip() == "_m_h5_tk":
            cookie_value = value.strip()
            if _token_from_value(cookie_value):
                return cookie_value
    return ""


def _data_string(trade_status: str, page: int, page_size: int) -> str:
    param = json.dumps(
        {
            "tradeStatus": trade_status,
            "page": int(page),
            "pageSize": int(page_size),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return json.dumps(
        {"serviceId": ORDER_SERVICE_ID, "param": param},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _sign(token: str, timestamp: str, data: str) -> str:
    raw = f"{token}&{timestamp}&{ORDER_APP_KEY}&{data}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


async def _post_order_request(
    token: str,
    cookies: list[dict[str, Any]],
    *,
    page: int,
    page_size: int,
) -> UpstreamResponse:
    data = _data_string("waitbuyerpay", page, page_size)
    timestamp = str(int(datetime.now(timezone.utc).timestamp() * 1000))
    params = {
        "jsv": "2.7.4",
        "appKey": ORDER_APP_KEY,
        "t": timestamp,
        "sign": _sign(token, timestamp, data),
        "api": ORDER_API,
        "v": ORDER_API_VERSION,
        "type": "originaljson",
        "dataType": "json",
    }
    headers = {
        "user-agent": ORDER_USER_AGENT,
        "referer": ORDER_REFERER,
        "origin": ORDER_ORIGIN,
        "content-type": "application/x-www-form-urlencoded;charset=UTF-8",
        "cookie": _cookie_header(cookies),
    }
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
        response = await client.post(
            ORDER_URL,
            params=params,
            content=urlencode({"data": data}).encode("utf-8"),
            headers=headers,
        )
    try:
        payload = response.json()
    except ValueError:
        payload = None
    return UpstreamResponse(
        status_code=response.status_code,
        payload=payload,
        set_cookies=response.headers.get_list("set-cookie"),
    )


async def _read_browser_cookie_bag(
    account_id: str,
) -> tuple[list[dict[str, Any]], str]:
    try:
        data = await bridge_for(account_id).call(
            "browser.cookies1688", {}, timeout=15.0,
        )
    except BridgeError as exc:
        raise Orders1688Error(
            f"{account_id} 浏览器通道不可用：{exc}",
            code="BROWSER_CHANNEL_UNAVAILABLE",
            status_code=503,
        ) from exc
    cookies = data.get("cookies") if isinstance(data, dict) else None
    if not isinstance(cookies, list) or not cookies:
        raise Orders1688Error(
            f"{account_id} 浏览器中没有可用的 1688 登录 Cookie",
            code="1688_COOKIE_MISSING",
            status_code=503,
        )
    return cookies, str(data.get("via") or "")


async def _load_browser_cookies(account_id: str) -> list[dict[str, Any]]:
    cookies, _via = await _read_browser_cookie_bag(account_id)
    selected = _request_cookies(cookies)
    if not selected:
        raise Orders1688Error(
            f"{account_id} 浏览器中没有适用于 h5api.m.1688.com 的 Cookie",
            code="1688_COOKIE_MISSING",
            status_code=503,
        )
    return selected


def _ret_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    ret = payload.get("ret")
    if isinstance(ret, list):
        return " | ".join(str(item) for item in ret)
    return str(ret or "")


def _is_token_error(ret: str) -> bool:
    return any(marker in ret for marker in (
        "FAIL_SYS_TOKEN_EXOIRED",
        "FAIL_SYS_TOKEN_EXPIRED",
        "FAIL_SYS_TOKEN_EMPTY",
    ))


def _raise_upstream(ret: str, response: UpstreamResponse) -> None:
    if response.status_code != 200 or not isinstance(response.payload, dict):
        raise Orders1688Error(
            f"1688 订单接口响应异常（HTTP {response.status_code}）",
            code="1688_UPSTREAM_BAD_RESPONSE",
        )
    if "FAIL_SYS_USER_VALIDATE" in ret:
        raise Orders1688Error(
            "1688 要求账号完成滑块/安全验证；本次请求已停止，未循环重试",
            code="1688_USER_VALIDATE",
            status_code=429,
        )
    if "SESSION_EXPIRED" in ret or "FAIL_SYS_SESSION" in ret:
        raise Orders1688Error(
            "1688 登录会话已失效，请在对应浏览器通道重新登录",
            code="1688_SESSION_EXPIRED",
            status_code=503,
        )
    if not ret.startswith("SUCCESS::"):
        raise Orders1688Error(
            f"1688 订单接口拒绝请求：{ret or '未知错误'}",
            code="1688_UPSTREAM_REJECTED",
        )


def _extract_order_list(payload: dict[str, Any]) -> list[dict[str, Any]]:
    outer = payload.get("data")
    result = outer.get("data", {}).get("result") if isinstance(outer, dict) else None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError as exc:
            raise Orders1688Error(
                "1688 返回的 result 不是合法 JSON",
                code="1688_RESULT_INVALID",
            ) from exc
    else:
        parsed = result

    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if not isinstance(parsed, dict):
        return []
    inner = parsed.get("data")
    if isinstance(inner, list):
        return [item for item in inner if isinstance(item, dict)]
    if isinstance(inner, dict):
        for key in ("data", "list", "result", "orders"):
            value = inner.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _parse_datetime(value: Any, *, end_of_date: bool = False) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or (
        isinstance(value, str) and value.strip().isdigit()
    ):
        number = float(value)
        if number > 10_000_000_000:
            number /= 1000.0
        return datetime.fromtimestamp(number, timezone.utc).astimezone(CHINA_TZ)

    text = str(value).strip()
    if len(text) == 10:
        try:
            day = datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            return None
        moment = time.max if end_of_date else time.min
        return datetime.combine(day, moment, tzinfo=CHINA_TZ)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=CHINA_TZ)
    return parsed.astimezone(CHINA_TZ)


def _time_window(
    days: int,
    start: str | None,
    end: str | None,
    *,
    now: datetime | None = None,
) -> tuple[datetime, datetime]:
    current = (now or datetime.now(CHINA_TZ)).astimezone(CHINA_TZ)
    if start or end:
        lower = _parse_datetime(start) if start else datetime(1970, 1, 1, tzinfo=CHINA_TZ)
        upper = _parse_datetime(end, end_of_date=True) if end else current
        if lower is None or upper is None:
            raise Orders1688Error(
                "start/end 必须是 YYYY-MM-DD 或合法 ISO 时间",
                code="INVALID_TIME_RANGE",
                status_code=422,
            )
        if lower > upper:
            raise Orders1688Error(
                "start 不能晚于 end",
                code="INVALID_TIME_RANGE",
                status_code=422,
            )
        return lower, upper
    return current - timedelta(days=max(1, int(days))), current


def _text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def _first(source: dict[str, Any], *keys: str, default: Any = "") -> Any:
    for key in keys:
        if key in source and source[key] not in (None, ""):
            return source[key]
    return default


def _display_spec(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = [_display_spec(item) for item in value]
        return "；".join(part for part in parts if part)
    if isinstance(value, dict):
        label = _first(value, "name", "label", "specName", "attributeName")
        text = _first(value, "value", "valueText", "specValue", "text")
        if label or text:
            return f"{_text(label)}:{_text(text)}".strip(":")
        return "；".join(
            f"{key}:{_display_spec(item)}"
            for key, item in value.items()
            if _display_spec(item)
        )
    return str(value)


def _quantity(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() else value
    text = str(value or "").strip()
    if text.isdigit():
        return int(text)
    return text


def _map_item(item: dict[str, Any]) -> dict[str, Any]:
    spec_value = _first(
        item,
        "spec",
        "specInfo",
        "skuInfo",
        "skuDesc",
        "skuName",
        "specification",
        "specificationName",
        "sku",
    )
    return {
        "title": _text(_first(
            item,
            "itemTitle",
            "productTitle",
            "offerTitle",
            "goodsTitle",
            "title",
            "subject",
            "name",
        )),
        "spec": _display_spec(spec_value),
        "qty": _quantity(_first(
            item,
            "quantity",
            "qty",
            "amount",
            "buyAmount",
            "num",
            "itemQuantity",
            default=0,
        )),
        "price": _text(_first(
            item,
            "price",
            "unitPrice",
            "productPrice",
            "tradePrice",
            "realPrice",
            "priceStr",
        )),
    }


def _map_order(order: dict[str, Any]) -> dict[str, Any]:
    buyer = order.get("buyerInfo") if isinstance(order.get("buyerInfo"), dict) else {}
    seller = order.get("sellerInfo") if isinstance(order.get("sellerInfo"), dict) else {}
    raw_entries = _first(
        order,
        "orderEntries",
        "orderEntryList",
        "orderItems",
        "items",
        default=[],
    )
    entries = raw_entries if isinstance(raw_entries, list) else []
    return {
        "order_id": _text(_first(order, "idStr", "orderId", "id")),
        "status": _text(order.get("status")),
        "status_label": _text(order.get("statusLabel")),
        "gmt_create": _text(order.get("gmtCreate")),
        "buyer_feedback": _text(order.get("buyerFeedBack")),
        "order_place_name": _text(_first(
            buyer,
            "orderPlaceName",
            "accountName",
            "loginId",
        )),
        "seller_name": _text(_first(
            seller,
            "companyName",
            "sellerName",
            "shopName",
        )),
        "seller_url": _text(_first(
            seller,
            "companyUrl",
            "shopUrl",
            "sellerUrl",
        )),
        "sum_payment": _text(_first(
            order,
            "sumPayment",
            "totalPayment",
            "payment",
        )),
        "carriage": _text(_first(
            order,
            "carriage",
            "postage",
            "freight",
        )),
        "items": [_map_item(item) for item in entries if isinstance(item, dict)],
    }


def _orders_in_window(
    orders: list[dict[str, Any]],
    lower: datetime,
    upper: datetime,
) -> list[dict[str, Any]]:
    result = []
    for order in orders:
        moment = _parse_datetime(order.get("gmtCreate"))
        if moment is not None and not (lower <= moment <= upper):
            continue
        mapped = _map_order(order)
        # gmtCreate 是数字时间戳时统一成接口约定的上海时间文本；原始文本保持原样。
        raw_time = order.get("gmtCreate")
        if moment is not None and (
            isinstance(raw_time, (int, float))
            or (isinstance(raw_time, str) and raw_time.strip().isdigit())
        ):
            mapped["gmt_create"] = moment.strftime("%Y-%m-%d %H:%M:%S")
        result.append(mapped)
    return result


async def fetch_waitpay_orders(
    *,
    account_id: str,
    days: int = 3,
    start: str | None = None,
    end: str | None = None,
    page: int = 1,
    page_size: int = 50,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """获取指定账户的待付款订单，并按请求时间窗口过滤。"""
    account = accounts.get_account(account_id)
    lower, upper = _time_window(days, start, end, now=now)

    async with _account_lock(account.id):
        cookies = await _load_browser_cookies(account.id)
        browser_token_cookie = next(
            (
                str(cookie.get("value") or "")
                for cookie in cookies
                if cookie.get("name") == "_m_h5_tk"
                and _token_from_cookie(cookie)
            ),
            "",
        )
        if browser_token_cookie:
            token = _token_from_value(browser_token_cookie)
            request_cookies = cookies
        else:
            cached_cookie = _TOKEN_CACHE.get(account.id, "")
            token = _token_from_value(cached_cookie)
            request_cookies = (
                _with_token_cookie(cookies, cached_cookie) if cached_cookie else cookies
            )

        try:
            response = await _post_order_request(
                token,
                request_cookies,
                page=page,
                page_size=page_size,
            )
        except httpx.HTTPError as exc:
            raise Orders1688Error(
                f"请求 1688 订单接口失败：{exc}",
                code="1688_NETWORK_ERROR",
            ) from exc

        ret = _ret_text(response.payload)
        if _is_token_error(ret):
            refreshed_cookie = _token_cookie_from_set_cookie(response.set_cookies)
            if not refreshed_cookie:
                raise Orders1688Error(
                    "1688 要求刷新 mtop token，但响应没有返回新的 _m_h5_tk",
                    code="1688_TOKEN_REFRESH_MISSING",
                )
            _TOKEN_CACHE[account.id] = refreshed_cookie
            refreshed_token = _token_from_value(refreshed_cookie)
            request_cookies = _with_token_cookie(cookies, refreshed_cookie)
            try:
                # 交接说明明确：令牌过期只允许重发一次。
                response = await _post_order_request(
                    refreshed_token,
                    request_cookies,
                    page=page,
                    page_size=page_size,
                )
            except httpx.HTTPError as exc:
                raise Orders1688Error(
                    f"刷新令牌后请求 1688 订单接口失败：{exc}",
                    code="1688_NETWORK_ERROR",
                ) from exc
            ret = _ret_text(response.payload)

        _raise_upstream(ret, response)
        if isinstance(response.payload, dict):
            raw_orders = _extract_order_list(response.payload)
            return _orders_in_window(raw_orders, lower, upper)
        return []


async def get_realtime_account_credentials(account_id: str) -> dict[str, Any]:
    """从对应 Chrome 通道即时读取，不读取缓存、不触发 mtop 请求。"""
    account = accounts.get_account(account_id)
    raw_cookies, via = await _read_browser_cookie_bag(account.id)
    cookies = _request_cookies(raw_cookies)
    if not cookies:
        raise Orders1688Error(
            f"{account.id} 浏览器中没有适用于 h5api.m.1688.com 的 Cookie",
            code="1688_COOKIE_MISSING",
            status_code=503,
        )

    token_cookie = next(
        (cookie for cookie in cookies if cookie.get("name") == "_m_h5_tk"),
        None,
    )
    token_cookie_value = str((token_cookie or {}).get("value") or "")
    token = _token_from_value(token_cookie_value) if token_cookie_value else ""
    cookie_expires = float((token_cookie or {}).get("expires") or -1)
    expires_at = (
        int(cookie_expires * 1000)
        if cookie_expires > 0
        else None
    )
    login_markers = [
        str(cookie.get("name"))
        for cookie in cookies
        if cookie.get("name") in {
            "unb", "aui", "cnaui", "_nk_", "tracknick",
            "__cn_logon_id__", "c_mid",
        }
    ]
    return {
        "ok": True,
        "account": account.id,
        "account_name": account.name,
        "username": account.username,
        "source": "chrome_cdp",
        "via": via,
        "captured_at": int(datetime.now(timezone.utc).timestamp() * 1000),
        "token": token,
        "token_status": "present" if token else "missing",
        "token_cookie": (
            f"_m_h5_tk={token_cookie_value}" if token_cookie_value else ""
        ),
        "token_cookie_expires_at": expires_at,
        "cookie": _cookie_header(cookies),
        "cookie_count": len(cookies),
        "cookies": cookies,
        "login_markers": sorted(set(login_markers)),
    }


async def _refresh_browser_1688_page(
    account_id: str,
    *,
    wait_ms: int,
) -> dict[str, Any]:
    try:
        data = await bridge_for(account_id).call(
            "browser.refresh1688Page",
            {"waitMs": int(wait_ms)},
            timeout=max(20.0, wait_ms / 1000.0 + 15.0),
        )
    except BridgeError as exc:
        raise Orders1688Error(
            f"{account_id} 刷新 1688 页面失败：{exc}",
            code="BROWSER_REFRESH_FAILED",
            status_code=503,
        ) from exc
    if not isinstance(data, dict) or not data.get("ok"):
        raise Orders1688Error(
            f"{account_id} 刷新 1688 页面没有成功完成",
            code="BROWSER_REFRESH_FAILED",
            status_code=503,
        )
    return data


async def refresh_account_1688_page(
    account_id: str,
    *,
    wait_ms: int = 6000,
) -> dict[str, Any]:
    """刷新一个指定账户的正常 1688 页面，并返回刷新前后的 token 状态。"""
    account = accounts.get_account(account_id)
    bounded_wait = max(0, min(15000, int(wait_ms)))
    async with _account_lock(account.id):
        before = await get_realtime_account_credentials(account.id)
        refreshed = await _refresh_browser_1688_page(
            account.id,
            wait_ms=bounded_wait,
        )
        after = await get_realtime_account_credentials(account.id)
    return {
        "ok": True,
        "account": account.id,
        "account_name": account.name,
        "page_url": str(refreshed.get("url") or ""),
        "page_title": str(refreshed.get("title") or ""),
        "reloaded": bool(refreshed.get("reloaded")),
        "opened": bool(refreshed.get("opened")),
        "wait_ms": bounded_wait,
        "token_before": before.get("token_status"),
        "token_after": after.get("token_status"),
        "token_generated": (
            before.get("token_status") != "present"
            and after.get("token_status") == "present"
        ),
        "captured_at": after.get("captured_at"),
    }


def clear_runtime_caches() -> None:
    """测试或账户重登后可清空内存 token。"""
    _TOKEN_CACHE.clear()
