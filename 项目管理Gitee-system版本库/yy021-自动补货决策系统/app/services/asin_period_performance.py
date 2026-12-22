# -*- coding: utf-8 -*-
"""ASIN 指定时间段经营指标查询。

口径与每日同步使用的领星经营利润报表一致：
  - 数据源：bd/profit/report/report/asin/list
  - 日期：startDate、endDate（均含当天）
  - 毛利润：grossProfit
  - 毛利率：grossRate（0~1 小数）
  - 销量：totalSalesQuantity

数据库里的 profit_report_stats 是按截止日保存的滚动窗口快照，无法通过快照加减
准确还原任意区间，因此本接口直接携带调用方指定的起止日期请求领星报表。
"""

import re
from datetime import date, timedelta

from app.services.lx_station import StationError, station_proxy
from app.services.station_registry import ROUTE_PROFIT_REPORT

PROFIT_REPORT_URL = "https://gw.lingxingerp.com/bd/profit/report/report/asin/list"
DEFAULT_MIDS = [1]


def _to_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _to_int(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return None


def _build_payload(
    asin: str,
    start_date: str,
    end_date: str,
    *,
    offset: int = 0,
    length: int = 100,
) -> dict:
    """构造经营利润报表请求；参数类型保持领星网页接口约定。"""
    return {
        "startDate": start_date,
        "endDate": end_date,
        "offset": offset,
        "length": length,
        "mids": DEFAULT_MIDS,
        "sids": [],
        "currencyCode": "",
        "cids": [],
        "bids": [],
        "principalUids": [],
        "productDeveloperUids": [],
        "searchField": "asin",
        "searchValue": [asin],
        "sortField": "grossProfit",
        "sortType": "desc",
        "isDisplayByDate": "",
        "version": "",
        "listingTagIds": [],
        "isMonthly": False,
        "orderStatus": "Disbursed",
        "transactionStatus": [],
        "req_time_sequence": "/bd/profit/report/report/asin/list$$1",
    }


def _record_matches_asin(item: dict, asin: str) -> bool:
    """服务站可能忽略 searchValue，汇总前再次精确校验 ASIN。"""
    raw = str(item.get("asins") or item.get("asin") or "")
    values = {part.strip().upper() for part in re.split(r"[,;，；\s]+", raw) if part.strip()}
    return asin.upper() in values


def aggregate_profit_records(asin: str, records: list[dict]) -> dict | None:
    """汇总同一 ASIN 的报表记录。

    正常情况下领星按 ASIN 只返回一条；若同一 ASIN 分属多个店铺而返回多条，
    毛利润和销量求和，毛利率按各条销售额加权。
    """
    matched = [item for item in records if isinstance(item, dict) and _record_matches_asin(item, asin)]
    if not matched:
        return None

    gross_profits = [v for item in matched if (v := _to_float(item.get("grossProfit"))) is not None]
    sales_quantities = [
        v for item in matched if (v := _to_int(item.get("totalSalesQuantity"))) is not None
    ]
    gross_rates = [v for item in matched if (v := _to_float(item.get("grossRate"))) is not None]
    sales_amounts = [
        v for item in matched if (v := _to_float(item.get("totalSalesAmount"))) is not None
    ]
    ad_costs = [
        v for item in matched if (v := _to_float(item.get("totalAdsCost"))) is not None
    ]

    gross_rate = None
    if len(matched) == 1 and gross_rates:
        gross_rate = gross_rates[0]
    else:
        rated = []
        for item in matched:
            rate = _to_float(item.get("grossRate"))
            amount = _to_float(item.get("totalSalesAmount"))
            if rate is not None and amount is not None and amount > 0:
                rated.append((rate, amount))
        if rated:
            total_rated_amount = sum(amount for _, amount in rated)
            gross_rate = sum(rate * amount for rate, amount in rated) / total_rated_amount
        else:
            profit_amounts = []
            for item in matched:
                profit = _to_float(item.get("grossProfit"))
                amount = _to_float(item.get("totalSalesAmount"))
                if profit is not None and amount is not None and amount > 0:
                    profit_amounts.append((profit, amount))
            total_profit = sum(profit for profit, _ in profit_amounts)
            total_amount = sum(amount for _, amount in profit_amounts)
            if profit_amounts and total_amount != 0:
                gross_rate = total_profit / total_amount

    return {
        "gross_profit": round(sum(gross_profits), 2) if gross_profits else None,
        "gross_rate": round(gross_rate, 6) if gross_rate is not None else None,
        "sales_quantity": sum(sales_quantities) if sales_quantities else None,
        "sales_amount": round(sum(sales_amounts), 2) if sales_amounts else None,
        "ad_spend": round(abs(sum(ad_costs)), 2) if ad_costs else None,
    }


def fetch_asin_period_profit(asin: str, start_date: str, end_date: str) -> dict | None:
    """实时查询领星指定区间的 ASIN 经营指标。

    该函数会发起阻塞 HTTP 请求，FastAPI 路由中应放入线程执行。
    """
    payload = _build_payload(asin, start_date, end_date)
    response = station_proxy(
        url=PROFIT_REPORT_URL,
        body=payload,
        auto_pagination=True,
        station_route=ROUTE_PROFIT_REPORT,
    )
    if not isinstance(response, dict) or not response.get("success"):
        message = response.get("message") if isinstance(response, dict) else None
        raise StationError(f"经营利润报表调用失败: {message or '未返回有效数据'}")
    records = [item for item in (response.get("data") or []) if isinstance(item, dict)]
    return aggregate_profit_records(asin, records)


def fetch_asins_period_profit(
    asins: list[str],
    start_date: str,
    end_date: str,
) -> dict[str, dict]:
    """一次性查询同一日期区间的多个 ASIN 经营指标。"""
    normalized = list(dict.fromkeys(
        str(asin or "").strip().upper() for asin in asins if str(asin or "").strip()
    ))
    if not normalized:
        return {}
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    if (end - start).days + 1 > 90:
        merged: dict[str, dict] = {}
        cursor = start
        while cursor <= end:
            chunk_end = min(end, cursor + timedelta(days=89))
            part = fetch_asins_period_profit(
                normalized,
                cursor.isoformat(),
                chunk_end.isoformat(),
            )
            for asin, values in part.items():
                target = merged.setdefault(asin, {
                    "gross_profit": 0.0,
                    "gross_rate": None,
                    "sales_quantity": 0,
                    "sales_amount": 0.0,
                    "ad_spend": 0.0,
                    "_rate_weight": 0.0,
                    "_rate_amount": 0.0,
                })
                target["gross_profit"] += values.get("gross_profit") or 0
                target["sales_quantity"] += values.get("sales_quantity") or 0
                target["sales_amount"] += values.get("sales_amount") or 0
                target["ad_spend"] += values.get("ad_spend") or 0
                rate = values.get("gross_rate")
                amount = values.get("sales_amount") or 0
                if rate is not None and amount > 0:
                    target["_rate_weight"] += rate * amount
                    target["_rate_amount"] += amount
            cursor = chunk_end + timedelta(days=1)
        for values in merged.values():
            values["gross_profit"] = round(values["gross_profit"], 2)
            values["sales_amount"] = round(values["sales_amount"], 2)
            values["ad_spend"] = round(values["ad_spend"], 2)
            if values["_rate_amount"] > 0:
                values["gross_rate"] = round(
                    values["_rate_weight"] / values["_rate_amount"], 6
                )
            elif values["sales_amount"] > 0:
                values["gross_rate"] = round(
                    values["gross_profit"] / values["sales_amount"], 6
                )
            values.pop("_rate_weight", None)
            values.pop("_rate_amount", None)
        return merged
    payload = _build_payload(
        normalized[0],
        start_date,
        end_date,
        length=min(max(len(normalized), 100), 1000),
    )
    payload["searchValue"] = normalized
    response = station_proxy(
        url=PROFIT_REPORT_URL,
        body=payload,
        auto_pagination=True,
        station_route=ROUTE_PROFIT_REPORT,
    )
    if not isinstance(response, dict) or not response.get("success"):
        message = response.get("message") if isinstance(response, dict) else None
        raise StationError(f"经营利润报表批量调用失败: {message or '未返回有效数据'}")
    records = [item for item in (response.get("data") or []) if isinstance(item, dict)]
    result = {}
    for asin in normalized:
        metrics = aggregate_profit_records(asin, records)
        if metrics is not None:
            result[asin] = metrics
    return result
