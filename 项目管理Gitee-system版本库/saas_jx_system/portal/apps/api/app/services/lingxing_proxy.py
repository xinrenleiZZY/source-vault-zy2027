"""
领星API服务站直连（/api/proxy）

用途：yy021 的 period-profit 封装只透传 asin/start/end，拿不到原生 CNY 和按月；
这里直接向领星API服务站发送完整的上游报表请求体，支持：
    currencyCode: CNY / USD
    isMonthly: true / false

鉴权：X-User-Id + X-User-Token（专用服务账号 xiaohui，避免顶掉补货系统账号的 token）
账号：account=xiazhanggui（使用该领星账号在服务站里的全局登录态）
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from typing import Optional

from app.services.cache import get_json, set_json

LX_PROXY_BASE = os.getenv(
    "LX_PROXY_BASE", "http://host.docker.internal:7788"
).rstrip("/")
LX_PROXY_USER_ID = os.getenv("LX_PROXY_USER_ID", "xiaohui")
LX_PROXY_PASSWORD = os.getenv("LX_PROXY_PASSWORD", "")
LX_PROXY_ACCOUNT = os.getenv("LX_PROXY_ACCOUNT", "xiazhanggui")
LX_PROXY_TIMEOUT = float(os.getenv("LX_PROXY_TIMEOUT", "60"))
LX_PROXY_CACHE_TTL = float(os.getenv("LX_PROXY_CACHE_TTL", "120"))
# 客户端并发阀门：服务站实测可承受 8 路，小汇默认 4 路留余量
LX_PROXY_CONCURRENCY = int(os.getenv("LX_PROXY_CONCURRENCY", "4"))
# 领星经营利润报表单次 searchValue 数组的 ASIN 数
LX_PROFIT_BATCH_SIZE = int(os.getenv("LX_PROFIT_BATCH_SIZE", "20"))

PROFIT_URL = "https://gw.lingxingerp.com/bd/profit/report/report/asin/list"


class LingxingProxyError(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(LX_PROXY_BASE and LX_PROXY_USER_ID and LX_PROXY_PASSWORD)


def currency_options(text: str) -> tuple[str, bool]:
    """解析币种与按月；默认 CNY，只有明确说 USD/美元才用美元。"""
    q = text or ""
    currency = "USD" if ("USD" in q.upper() or "美元" in q) else "CNY"
    monthly = any(k in q for k in ("按月", "月度", "每月", "分月"))
    return currency, monthly


_TOKEN: Optional[str] = None
_TOKEN_LOCK = threading.Lock()
_SEM: Optional[asyncio.Semaphore] = None
_SEM_LOCK = threading.Lock()
_CATALOG: Optional[list[dict]] = None
_CATALOG_AT = 0.0


def _semaphore() -> asyncio.Semaphore:
    global _SEM
    with _SEM_LOCK:
        if _SEM is None:
            _SEM = asyncio.Semaphore(max(1, LX_PROXY_CONCURRENCY))
        return _SEM


def _http_json(url: str, payload: dict, headers: Optional[dict] = None,
               timeout: float = 30) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            pass
        raise LingxingProxyError(
            f"领星API服务站返回 HTTP {e.code} {detail}".strip()
        ) from e
    except Exception as e:
        raise LingxingProxyError(
            f"领星API服务站不可达：{type(e).__name__}: {e}"
        ) from e
    try:
        return json.loads(body)
    except Exception as e:
        raise LingxingProxyError(f"领星API服务站返回非 JSON：{body[:120]}") from e


def _login() -> str:
    global _TOKEN
    with _TOKEN_LOCK:
        data = _http_json(
            f"{LX_PROXY_BASE}/api/user/login",
            {"user_id": LX_PROXY_USER_ID, "password": LX_PROXY_PASSWORD},
            timeout=15,
        )
        if not data.get("success") or not data.get("user_token"):
            raise LingxingProxyError(
                f"领星API服务站登录失败：{data.get('message') or data}"
            )
        _TOKEN = data["user_token"]
        return _TOKEN


def _call_proxy(body: dict) -> dict:
    global _TOKEN
    for attempt in (0, 1):
        if not _TOKEN:
            _login()
        headers = {
            "X-User-Id": LX_PROXY_USER_ID,
            "X-User-Token": _TOKEN or "",
        }
        data = _http_json(
            f"{LX_PROXY_BASE}/api/proxy",
            body,
            headers=headers,
            timeout=LX_PROXY_TIMEOUT,
        )
        if data.get("success"):
            return data
        if data.get("error") == "unauthorized" and attempt == 0:
            _TOKEN = None
            continue
        raise LingxingProxyError(
            f"领星报表查询失败：{data.get('message') or data.get('error') or data}"
        )
    raise LingxingProxyError("领星API服务站鉴权失败")


def _get_json(path: str, timeout: float = 30) -> dict:
    global _TOKEN
    for attempt in (0, 1):
        if not _TOKEN:
            _login()
        req = urllib.request.Request(
            f"{LX_PROXY_BASE}{path}",
            headers={
                "X-User-Id": LX_PROXY_USER_ID,
                "X-User-Token": _TOKEN or "",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401 and attempt == 0:
                _TOKEN = None
                continue
            raise LingxingProxyError(
                f"领星API服务站返回 HTTP {e.code}"
            ) from e
        except Exception as e:
            raise LingxingProxyError(
                f"领星API服务站不可达：{type(e).__name__}: {e}"
            ) from e
        if data.get("success") is False and data.get("error") == "unauthorized" and attempt == 0:
            _TOKEN = None
            continue
        return data
    raise LingxingProxyError("领星API服务站鉴权失败")


def list_api_catalog(force: bool = False) -> list[dict]:
    """拉取服务站接口库（36 个接口），缓存 10 分钟。"""
    global _CATALOG, _CATALOG_AT
    if not force and _CATALOG is not None and time.monotonic() - _CATALOG_AT < 600:
        return _CATALOG
    data = _get_json("/api/api-lib/list", timeout=45)
    if not data.get("success"):
        raise LingxingProxyError(
            f"接口目录获取失败：{data.get('message') or data.get('error')}"
        )
    _CATALOG = data.get("apis") or []
    _CATALOG_AT = time.monotonic()
    return _CATALOG


async def call_named_api(
    api_name: Optional[str] = None,
    api_id: Optional[str] = None,
    params: Optional[dict] = None,
) -> dict:
    """按接口库名称/ID 调用，参数原样透传给领星（服务站自动合并默认参数）。"""
    if not api_name and not api_id:
        raise LingxingProxyError("缺少 api_name/api_id")
    body = {
        "account": LX_PROXY_ACCOUNT,
        "body": params or {},
    }
    if api_id:
        body["api_id"] = api_id
    else:
        body["api_name"] = api_name
    async with _semaphore():
        return await asyncio.to_thread(_call_proxy, body)


def _profit_payload(asin: str, start_date: str, end_date: str,
                    currency: str, monthly: bool) -> dict:
    return {
        "startDate": start_date,
        "endDate": end_date,
        "offset": 0,
        "length": 200,
        "mids": [],
        "sids": [],
        "currencyCode": currency.upper(),
        "cids": [],
        "bids": [],
        "principalUids": [],
        "performancePrincipalUids": [],
        "productDeveloperUids": [],
        "searchField": "asin",
        "searchValue": [asin],
        "sortField": "totalSalesQuantity",
        "sortType": "desc",
        "isDisplayByDate": "",
        "version": "",
        "listingTagIds": [],
        "isMonthly": bool(monthly),
        "orderStatus": "Disbursed",
        "transactionStatus": [],
        "req_time_sequence": "/bd/profit/report/report/asin/list$$19",
    }


def _month_end(year: int, month: int) -> date:
    if month == 12:
        return date(year, 12, 31)
    return date(year, month + 1, 1) - timedelta(days=1)


def month_chunks(start_date: str, end_date: str) -> list[tuple[str, str, str]]:
    """把区间拆成自然月，返回 [(start,end,'YYYY-MM'), ...]。"""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    chunks: list[tuple[str, str, str]] = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        chunk_start = max(start, cursor)
        chunk_end = min(end, _month_end(cursor.year, cursor.month))
        chunks.append((
            chunk_start.isoformat(),
            chunk_end.isoformat(),
            f"{cursor.year:04d}-{cursor.month:02d}",
        ))
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)
    return chunks


def _num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def normalize_rows(rows: list[dict], asin: str, start_date: str,
                   end_date: str, currency: str, monthly: bool) -> list[dict]:
    """把领星行按 ASIN（按月时再按月份）聚合成卡片所需的扁平结构。"""
    groups: dict[str, dict] = {}
    for row in rows or []:
        if (row.get("asin") or "").upper() != asin.upper():
            continue
        key = (row.get("postedDateLocale") or "") if monthly else "period"
        g = groups.setdefault(key, {
            "gross": 0.0, "revenue": 0.0, "units": 0, "store": "",
            "name": "", "rate": None,
        })
        g["gross"] += _num(row.get("grossProfit"))
        g["revenue"] += _num(row.get("grossProfitIncome")) or _num(row.get("totalSalesAmount"))
        g["units"] += int(_num(row.get("totalSalesQuantity")))
        g["rate"] = _num(row.get("grossRate"))
        g["name"] = g["name"] or row.get("localName") or row.get("itemName") or ""
        g["store"] = g["store"] or row.get("storeName") or ""

    out: list[dict] = []
    for key, g in sorted(groups.items()):
        margin = (g["gross"] / g["revenue"]) if g["revenue"] else g["rate"]
        out.append({
            "asin": asin.upper(),
            "product_name": g["name"],
            "period": key if monthly else f"{start_date} 至 {end_date}",
            "gross_profit": round(g["gross"], 2),
            "gross_margin": round(margin or 0, 4),
            "gross_margin_pct": round((margin or 0) * 100, 2),
            "units": g["units"],
            "sales_amount": round(g["revenue"], 2),
            "currency": currency.upper(),
            "month": key if monthly else "",
            "store": g["store"],
            "source": "领星经营利润报表（领星API服务站直连）",
        })
    return out


def _profit_cache_key(values: tuple) -> str:
    raw = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"portal:lingxing:profit:v2:{digest}"


async def fetch_period_profit(
    tenant_id: int,
    asin: str,
    start_date: str,
    end_date: str,
    currency: str = "CNY",
    monthly: bool = False,
) -> list[dict]:
    key = (
        int(tenant_id),
        asin.upper(),
        start_date,
        end_date,
        currency.upper(),
        bool(monthly),
    )
    cache_key = _profit_cache_key(key)
    hit = await get_json(cache_key)
    if isinstance(hit, list):
        return hit

    async def fetch_range(s: str, e: str) -> list[dict]:
        payload = {
            "url": PROFIT_URL,
            "method": "POST",
            "account": LX_PROXY_ACCOUNT,
            # 按月时逐月查询，isMonthly 固定 False：
            # isMonthly=True 是另一种报表口径，和单月区间结果不一致
            "body": _profit_payload(asin, s, e, currency, False),
        }
        async with _semaphore():
            result = await asyncio.to_thread(_call_proxy, payload)
        return normalize_rows(
            result.get("data") or [], asin, s, e, currency, False
        )

    if monthly:
        chunks = month_chunks(start_date, end_date)
        parts = await asyncio.gather(
            *[fetch_range(s, e) for s, e, _ in chunks], return_exceptions=True
        )
        items: list[dict] = []
        errors: list[str] = []
        for (s, e, ym), part in zip(chunks, parts):
            if isinstance(part, BaseException):
                errors.append(f"{ym}：{part}")
                continue
            for it in part:
                it["month"] = ym
                it["range"] = f"{s} 至 {e}"
                it["period"] = f"{ym}（{s} 至 {e}）"
                items.append(it)
        if errors and not items:
            raise LingxingProxyError("；".join(errors))
        normalized = items
    else:
        normalized = await fetch_range(start_date, end_date)

    await set_json(cache_key, normalized, max(1, int(LX_PROXY_CACHE_TTL)))
    return normalized


def _profit_payload_many(
    asins: list[str], start_date: str, end_date: str, currency: str
) -> dict:
    """领星经营利润报表支持 searchValue 数组，一次请求可查多个 ASIN。"""
    payload = _profit_payload(asins[0], start_date, end_date, currency, False)
    payload["searchValue"] = asins
    # 一个 ASIN 可能有多店铺多行，预留足够长度
    payload["length"] = min(500, max(50, len(asins) * 20))
    return payload


async def _fetch_batch_rows(
    asins: list[str], start_date: str, end_date: str, currency: str
) -> list[dict]:
    rows: list[dict] = []
    offset = 0
    length = min(500, max(50, len(asins) * 20))
    # 多 ASIN × 多店铺可能超过单页长度，按 total 自动翻页（最多 5 页）
    for _ in range(5):
        body = _profit_payload_many(asins, start_date, end_date, currency)
        body["offset"] = offset
        body["length"] = length
        payload = {
            "url": PROFIT_URL,
            "method": "POST",
            "account": LX_PROXY_ACCOUNT,
            "body": body,
        }
        async with _semaphore():
            result = await asyncio.to_thread(_call_proxy, payload)
        page = result.get("data") or []
        rows.extend(page)
        total = result.get("total")
        if not page:
            break
        if total is not None:
            try:
                if len(rows) >= int(total):
                    break
            except (TypeError, ValueError):
                pass
        elif len(page) < length:
            # 没有 total 时，短页视为最后一页
            break
        offset += length
    return rows


async def fetch_period_profit_batch(
    tenant_id: int,
    asins: list[str],
    start_date: str,
    end_date: str,
    currency: str = "CNY",
    monthly: bool = False,
) -> list[dict]:
    """一次请求查询多个 ASIN；按月时每个自然月一次批量请求。"""
    clean = list(dict.fromkeys(a.strip().upper() for a in asins if a and a.strip()))
    if not clean:
        return []
    key = (
        int(tenant_id),
        tuple(sorted(clean)),
        start_date,
        end_date,
        currency.upper(),
        bool(monthly),
        "batch",
    )
    cache_key = _profit_cache_key(key)
    hit = await get_json(cache_key)
    if isinstance(hit, list):
        return hit

    async def fetch_chunk(s: str, e: str) -> list[dict]:
        rows = await _fetch_batch_rows(clean, s, e, currency)
        out: list[dict] = []
        for asin in clean:
            out.extend(normalize_rows(rows, asin, s, e, currency, False))
        return out

    if monthly:
        chunks = month_chunks(start_date, end_date)
        parts = await asyncio.gather(
            *[fetch_chunk(s, e) for s, e, _ in chunks], return_exceptions=True
        )
        items: list[dict] = []
        for (s, e, ym), part in zip(chunks, parts):
            if isinstance(part, BaseException):
                continue
            for it in part:
                it["month"] = ym
                it["range"] = f"{s} 至 {e}"
                it["period"] = f"{ym}（{s} 至 {e}）"
                items.append(it)
        normalized = items
    else:
        normalized = await fetch_chunk(start_date, end_date)

    await set_json(cache_key, normalized, max(1, int(LX_PROXY_CACHE_TTL)))
    return normalized


async def fetch_many(
    tenant_id: int,
    requests: list[dict],
    currency: str,
    monthly: bool,
) -> tuple[list[dict], list[str]]:
    if not requests:
        return [], []
    periods = {(r["start_date"], r["end_date"]) for r in requests}
    if len(requests) > 1 and len(periods) == 1:
        asins = list(dict.fromkeys(
            str(r["asin"]).upper() for r in requests
        ))
        start, end = next(iter(periods))
        chunks = [
            asins[i:i + max(1, LX_PROFIT_BATCH_SIZE)]
            for i in range(0, len(asins), max(1, LX_PROFIT_BATCH_SIZE))
        ]
        if len(chunks) == 1:
            try:
                items = await fetch_period_profit_batch(
                    tenant_id, asins, start, end, currency, monthly
                )
                missing = [
                    a for a in asins
                    if not any(str(it.get("asin", "")).upper() == a for it in items)
                ]
                return items, [f"{a}：未返回数据" for a in missing]
            except Exception:
                # 批量失败时退回逐 ASIN，保证可用性
                pass
        else:
            # 60 个 ASIN → 3 个 20 个一批的请求（按月则每个月再各 3 批）
            parts = await asyncio.gather(
                *[
                    fetch_period_profit_batch(
                        tenant_id, chunk, start, end, currency, monthly
                    )
                    for chunk in chunks
                ],
                return_exceptions=True,
            )
            items: list[dict] = []
            errors: list[str] = []
            for chunk, part in zip(chunks, parts):
                if isinstance(part, BaseException):
                    errors.append(f"批次 {len(chunk)} 个 ASIN 失败：{part}")
                    continue
                items.extend(part)
                missing = [
                    a for a in chunk
                    if not any(str(it.get("asin", "")).upper() == a for it in part)
                ]
                errors.extend(f"{a}：未返回数据" for a in missing)
            return items, errors
    results = await asyncio.gather(
        *[
            fetch_period_profit(
                tenant_id,
                r["asin"],
                r["start_date"],
                r["end_date"],
                currency,
                monthly,
            )
            for r in requests
        ],
        return_exceptions=True,
    )
    items: list[dict] = []
    errors: list[str] = []
    for req, res in zip(requests, results):
        if isinstance(res, BaseException):
            errors.append(f"{req['asin']}（{req['period_label']}）：{res}")
            continue
        items.extend(res)
    return items, errors
