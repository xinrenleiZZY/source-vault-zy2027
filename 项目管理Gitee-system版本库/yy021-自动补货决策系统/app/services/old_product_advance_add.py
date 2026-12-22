"""老品季节性提前加订独立计算。

规则边界：
  - 只处理老品节日产品，允许 1<=距开售日<=90 天。
  - 唯一分类标准是上一完整生命周期总利润率。
  - 生命周期按预计上架开售日～节日结束日，整体减一年作为上一周期。
  - 利润率为负时不展示 ASIN 报告栏目。
  - 本模块不修改 CalculationResult，也不进入现有补货评分/三裁判/批次流程。
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from datetime import date, datetime, timedelta
from typing import Iterable

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.festival_calendar import FestivalCalendar
from app.models.inventory import InventorySnapshot
from app.models.old_product_advance_add import (
    OldProductAdvanceAddExclusion,
    OldProductAdvanceAddResult,
)
from app.models.operator import Operator
from app.models.product import Product
from app.services import ai_eval
from app.services.asin_period_performance import (
    fetch_asin_period_profit,
    fetch_asins_period_profit,
)
from app.services.festival_lifecycle import (
    match_festival_name,
    resolve_festival,
    shift_date_years,
)
from app.services.sales_fallback import sum_daily_sales_dual
from app.services.operator_sync import clean_operator_name

logger = logging.getLogger(__name__)

TRIGGER_WINDOW_DAYS = 90
PURCHASE_PROFIT_THRESHOLD = 0.15
TITLE_PURCHASE = "老品季节性提前加订-建议采购"
TITLE_OBSERVE = "老品季节性提前加订-建议观察"
TITLE_DATA_MISSING = "老品季节性提前加订-数据待核实"
TITLE_BLOCKED = "老品季节性提前加订-禁止加订"
DECISION_LABELS = {
    "purchase": "建议采购",
    "observe": "观察",
    "data_missing": "数据待核实",
    "blocked": "禁止加订",
}
ASIN_PATTERN = re.compile(r"^[A-Z0-9]{10}$")
_PROFIT_REPORT_CIRCUIT_UNTIL = 0.0
_PROFIT_REPORT_CONSECUTIVE_FAILURES = 0
PROFIT_REPORT_TIMEOUT_SECONDS = 60
PROFIT_REPORT_CIRCUIT_SECONDS = 300
PROFIT_REPORT_FAILURE_THRESHOLD = 3
_PREFETCHED_PROFIT_METRICS: dict[tuple[str, date, date], dict] = {}


def _safe_int(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def normalize_exclusion_asin(value: str) -> str:
    """标准化排除名单 ASIN；Amazon ASIN 固定为 10 位字母数字。"""
    asin = str(value or "").strip().upper()
    if not ASIN_PATTERN.fullmatch(asin):
        raise ValueError(f"ASIN 格式不正确：{value}")
    return asin


def _safe_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def classify_profit_rate(profit_rate: float | None) -> tuple[str, str | None, bool]:
    """返回 (decision_key, title, visible)。

    0% 和 15% 都属于建议观察；只有严格大于 15% 才是建议采购。
    负利润标记为禁止加订，并在老品提前加订页面展示。
    """
    if profit_rate is None:
        return "data_missing", TITLE_DATA_MISSING, True
    if profit_rate > PURCHASE_PROFIT_THRESHOLD:
        return "purchase", TITLE_PURCHASE, True
    if profit_rate >= 0:
        return "observe", TITLE_OBSERVE, True
    return "blocked", TITLE_BLOCKED, True


def calculate_add_quantities(
    last_year_sales: int | None,
    box_quantity: int | None,
    current_inventory: int | None,
    in_transit_total: int | None = None,
) -> dict:
    """按需求计算基数、首批量和最终量；缺失数据返回 None 而不是猜测。

    在途已有数量说明首批加订已经发生，最终建议量固定为 0；首批理论量仍保留，
    便于追溯本次提前加订的原始规划。
    """
    base = int(last_year_sales) if last_year_sales is not None and int(last_year_sales) < 500 else None
    if last_year_sales is not None and int(last_year_sales) >= 500:
        base = 500

    box = _safe_int(box_quantity)
    box_rounding_applied = base is not None and box is not None and box > 0
    if base is None:
        first = None
    elif not box_rounding_applied:
        first = base
    else:
        first = int(math.ceil(base / box) * box)

    transit = _safe_int(in_transit_total)
    if transit is not None and transit > 0:
        final = 0
    elif first is None or not box_rounding_applied or current_inventory is None:
        final = None
    else:
        final = max(0, first - max(0, int(current_inventory)))
    return {
        "base_add_qty": base,
        "first_add_qty": first,
        "final_add_qty": final,
        "box_rounding_applied": box_rounding_applied,
    }


def choose_listing_cycle(records: Iterable, today: date) -> object | None:
    """选择开售日晚于 today 且不超过 90 天的最近一条节日记录。"""
    candidates = []
    for record in records:
        listing_date = _as_date(getattr(record, "listing_start", None))
        if listing_date is None:
            continue
        days = (listing_date - today).days
        if 0 < days <= TRIGGER_WINDOW_DAYS:
            candidates.append((days, listing_date, record))
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item[0], item[1]))[2]


def festival_year_candidates(today: date) -> tuple[int, int]:
    """跨年节日的开售日可能落在当前年，但归属下一节日周期。"""
    return today.year, today.year + 1


def advance_add_cycle_window(record) -> tuple[date, date] | None:
    """提前加订周期：上架开售日～节日结束日，首尾均包含。"""
    start = _as_date(getattr(record, "listing_start", None))
    end = _as_date(getattr(record, "festival_end", None))
    if end is None:
        end = _as_date(getattr(record, "festival_date", None))
    if start is None or end is None:
        return None
    if end < start:
        end = shift_date_years(end, 1)
    return start, end


def previous_festival_record(record, records: Iterable):
    """选择同一节日系列的上一年度记录。"""
    current_year = getattr(record, "festival_year", None)
    series_key = getattr(record, "series_key", None)
    festival = getattr(record, "festival", None)
    candidates = [
        item for item in records
        if getattr(item, "id", None) != getattr(record, "id", None)
        and (
            (series_key and getattr(item, "series_key", None) == series_key)
            or (not series_key and getattr(item, "festival", None) == festival)
        )
    ]
    previous = [
        item for item in candidates
        if current_year is None
        or (getattr(item, "festival_year", None) or 0) < current_year
    ]
    if not previous:
        return None
    return max(
        previous,
        key=lambda item: (
            getattr(item, "festival_year", None) or 0,
            _as_date(getattr(item, "listing_start", None)) or date.min,
        ),
    )


def previous_advance_add_cycle_window(record, previous_record=None) -> tuple[date, date] | None:
    """上一周期必须来自上一年度节日记录，禁止按当前周期简单减一年。"""
    if previous_record is None:
        return None
    return advance_add_cycle_window(previous_record)


async def _load_previous_festival_record(
    session: AsyncSession,
    record,
):
    current_year = getattr(record, "festival_year", None)
    series_key = getattr(record, "series_key", None)
    festival = getattr(record, "festival", None)
    query = select(FestivalCalendar).where(FestivalCalendar.id != record.id)
    if series_key:
        query = query.where(FestivalCalendar.series_key == series_key)
    elif festival:
        query = query.where(FestivalCalendar.festival == festival)
    else:
        return None
    if current_year is not None:
        query = query.where(FestivalCalendar.festival_year < current_year)
    return (await session.execute(
        query.order_by(
            FestivalCalendar.festival_year.desc(),
            FestivalCalendar.listing_start.desc(),
        ).limit(1)
    )).scalar_one_or_none()


async def prefetch_existing_cycle_metrics(
    session: AsyncSession,
    today: date,
    *,
    concurrency: int = 8,
) -> dict:
    """并发预取已有结果在新上一周期区间内的经营指标。"""
    _PREFETCHED_PROFIT_METRICS.clear()
    rows = (await session.execute(
        select(
            OldProductAdvanceAddResult.asin,
            OldProductAdvanceAddResult.listing_date,
            OldProductAdvanceAddResult.festival_name,
            OldProductAdvanceAddResult.calc_date,
        )
        .where(
            OldProductAdvanceAddResult.calc_date >= today - timedelta(days=7),
            OldProductAdvanceAddResult.calc_date <= today,
            OldProductAdvanceAddResult.visible.is_(True),
        )
        .order_by(
            OldProductAdvanceAddResult.calc_date.desc(),
            OldProductAdvanceAddResult.asin,
        )
    )).all()
    latest_by_asin = {}
    for asin, listing_date, festival_name, calc_date in rows:
        latest_by_asin.setdefault(asin, (listing_date, festival_name))
    if not latest_by_asin:
        return {"groups": 0, "requested_asins": 0, "matched_asins": 0, "errors": []}

    festival_names = {
        festival_name
        for _listing_date, festival_name in latest_by_asin.values()
        if festival_name
    }
    calendar_rows = (await session.execute(
        select(FestivalCalendar).where(
            FestivalCalendar.festival.in_(festival_names)
        )
    )).scalars().all()
    calendar_map = {
        (row.festival, _as_date(row.listing_start)): row
        for row in calendar_rows
        if _as_date(row.listing_start) is not None
    }

    jobs = []
    grouped = set()
    for asin, (listing_date, festival_name) in latest_by_asin.items():
        record = calendar_map.get((festival_name, listing_date))
        if record is None:
            continue
        window = previous_advance_add_cycle_window(
            record,
            previous_festival_record(record, calendar_rows),
        )
        if window is None:
            continue
        grouped.add(window)
        jobs.append((asin, *window))

    errors = []
    semaphore = asyncio.Semaphore(max(1, concurrency))
    matched = 0

    async def fetch_one(asin, start_date, end_date):
        nonlocal matched
        try:
            async with semaphore:
                values = await asyncio.wait_for(
                    asyncio.to_thread(
                        fetch_asin_period_profit,
                        asin,
                        start_date.isoformat(),
                        end_date.isoformat(),
                    ),
                    timeout=60,
                )
            if values is not None:
                _PREFETCHED_PROFIT_METRICS[(asin, start_date, end_date)] = values
                matched += 1
        except Exception as exc:  # noqa: BLE001
            message = str(exc)[:300]
            errors.append(message)
            logger.warning(
                "提前加订利润预取失败 ASIN=%s %s～%s: %s",
                asin, start_date, end_date, message,
            )

    await asyncio.gather(*(fetch_one(*job) for job in jobs))
    return {
        "groups": len(grouped),
        "requested_asins": len(jobs),
        "matched_asins": matched,
        "errors": errors,
    }


def _month_keys_between(start: date, end: date) -> list[str]:
    """返回日期窗口覆盖的自然月，首尾月按实际生命周期窗口统计。"""
    if end < start:
        return []
    result = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        result.append(f"{year}-{month:02d}")
        month += 1
        if month > 12:
            year += 1
            month = 1
    return result


def _empty_cycle_history(error: str | None = None) -> dict:
    return {
        "history_months": 0,
        "history_month_keys": [],
        "last_year_sales": None,
        "last_year_sales_amount": None,
        "last_year_gross_profit": None,
        "last_year_profit_rate": None,
        "last_year_ad_spend": None,
        "last_year_ad_sales": None,
        "last_year_acos": None,
        "sales_data_present": False,
        "profit_data_present": False,
        "ad_data_present": False,
        "performance_error": error,
    }


async def load_previous_cycle_metrics(
    asin: str,
    start_date: date,
    end_date: date,
) -> dict | None:
    """从领星经营利润报表读取上一生命周期精确区间的销量和毛利率。"""
    return await asyncio.to_thread(
        fetch_asin_period_profit,
        asin,
        start_date.isoformat(),
        end_date.isoformat(),
    )


async def _load_cycle_history(
    asin: str,
    session: AsyncSession,
    start_date: date | None,
    end_date: date | None,
    listing_date: date | None = None,
    before_date: date | None = None,
) -> dict:
    global _PROFIT_REPORT_CIRCUIT_UNTIL, _PROFIT_REPORT_CONSECUTIVE_FAILURES

    if start_date is None or end_date is None or end_date < start_date:
        return _empty_cycle_history("无法解析上一生命周期窗口")

    metrics = None
    error = None
    prefetched = _PREFETCHED_PROFIT_METRICS.get(
        (asin, start_date, end_date)
    )
    if prefetched is not None:
        metrics = prefetched
        _PROFIT_REPORT_CONSECUTIVE_FAILURES = 0
    elif time.monotonic() >= _PROFIT_REPORT_CIRCUIT_UNTIL:
        try:
            metrics = await asyncio.wait_for(
                load_previous_cycle_metrics(asin, start_date, end_date),
                timeout=PROFIT_REPORT_TIMEOUT_SECONDS,
            )
            _PROFIT_REPORT_CONSECUTIVE_FAILURES = 0
        except asyncio.TimeoutError:
            _PROFIT_REPORT_CONSECUTIVE_FAILURES += 1
            if _PROFIT_REPORT_CONSECUTIVE_FAILURES >= PROFIT_REPORT_FAILURE_THRESHOLD:
                _PROFIT_REPORT_CIRCUIT_UNTIL = (
                    time.monotonic() + PROFIT_REPORT_CIRCUIT_SECONDS
                )
            error = f"上一周期经营利润数据获取超时（{PROFIT_REPORT_TIMEOUT_SECONDS}秒）"
            logger.warning("[%s] %s", asin, error)
        except Exception as exc:  # noqa: BLE001
            _PROFIT_REPORT_CONSECUTIVE_FAILURES += 1
            if _PROFIT_REPORT_CONSECUTIVE_FAILURES >= PROFIT_REPORT_FAILURE_THRESHOLD:
                _PROFIT_REPORT_CIRCUIT_UNTIL = (
                    time.monotonic() + PROFIT_REPORT_CIRCUIT_SECONDS
                )
            error = f"上一周期经营利润数据获取失败: {str(exc)[:240]}"
            logger.warning("[%s] %s", asin, error)
    else:
        error = "上一周期经营利润服务暂不可用，使用最近一次成功结果"

    sales = _safe_int((metrics or {}).get("sales_quantity"))
    if sales is None:
        sales = await sum_daily_sales_dual(asin, start_date, end_date, session)
    sales_amount = _safe_float((metrics or {}).get("sales_amount"))
    gross_profit = _safe_float((metrics or {}).get("gross_profit"))
    profit_rate = _safe_float((metrics or {}).get("gross_rate"))
    ad_spend = _safe_float((metrics or {}).get("ad_spend"))
    month_keys = _month_keys_between(start_date, end_date)

    if (sales is None or profit_rate is None) and listing_date and before_date:
        previous_rows = (await session.execute(
            select(OldProductAdvanceAddResult)
            .where(
                OldProductAdvanceAddResult.asin == asin,
                OldProductAdvanceAddResult.listing_date == listing_date,
                OldProductAdvanceAddResult.calc_date < before_date,
                OldProductAdvanceAddResult.last_year_sales.isnot(None),
                OldProductAdvanceAddResult.last_year_profit_rate.isnot(None),
            )
            .order_by(OldProductAdvanceAddResult.calc_date.desc())
            .limit(20)
        )).scalars().all()
        previous = next(
            (
                row for row in previous_rows
                if _cached_period_matches(row, start_date, end_date)
            ),
            None,
        )
        if previous is not None:
            sales = previous.last_year_sales
            sales_amount = previous.last_year_sales_amount
            gross_profit = previous.last_year_gross_profit
            profit_rate = previous.last_year_profit_rate
            ad_spend = previous.last_year_ad_spend
            error = (
                f"上一周期经营数据实时获取失败，已使用 {previous.calc_date.isoformat()} "
                f"最近一次成功结果继续分析: {error or '未返回数据'}"
            )

    return {
        "history_months": len(month_keys),
        "history_month_keys": month_keys,
        "last_year_sales": sales,
        "last_year_sales_amount": sales_amount,
        "last_year_gross_profit": gross_profit,
        "last_year_profit_rate": profit_rate,
        "last_year_ad_spend": ad_spend,
        "last_year_ad_sales": None,
        "last_year_acos": None,
        "sales_data_present": sales is not None,
        "profit_data_present": profit_rate is not None,
        "ad_data_present": ad_spend is not None,
        "performance_error": error,
    }


def _cached_period_matches(
    row: OldProductAdvanceAddResult,
    start_date: date,
    end_date: date,
) -> bool:
    """缓存指标仅能复用于完全相同的上一周期区间。"""
    try:
        details = json.loads(row.source_details or "{}")
    except (TypeError, ValueError):
        return False
    period = details.get("上一个周期") or {}
    return (
        period.get("开始日期") == start_date.isoformat()
        and period.get("结束日期") == end_date.isoformat()
    )


def build_data_issues(
    history: dict,
    inventory: dict,
    listing_rating: float | None,
    box_quantity: int | None,
    visible: bool,
) -> list[str]:
    issues = []
    if not history.get("sales_data_present"):
        issues.append("上一周期销量缺失，需人工核实")
    if not history.get("profit_data_present"):
        issues.append("上一周期利润率缺失，需人工核实")
    if history.get("performance_error"):
        issues.append(history["performance_error"])
    if listing_rating is None:
        issues.append("当前 Listing 评分缺失")
    elif listing_rating < 4.3:
        issues.append("Listing 评分低于4.3，建议运营评估是否重新创建 Listing")
    if box_quantity is None or box_quantity <= 0:
        issues.append("箱规待补，仅计算理论加订量，不输出最终采购数量")
    if inventory.get("current_inventory") is None:
        issues.append("可用库存数据缺失，无法确定最终采购缺口")
    if inventory.get("in_transit_total") is None:
        issues.append("在途库存数据缺失，当前可用库存可能不完整")
    if not visible:
        issues.append("上一周期利润率为负，禁止加订")
    return issues


async def _load_inventory(product: Product, session: AsyncSession) -> dict:
    snap = (await session.execute(
        select(InventorySnapshot)
        .where(InventorySnapshot.asin == product.asin)
        .order_by(InventorySnapshot.snapshot_date.desc())
        .limit(1)
    )).scalar_one_or_none()

    def pick(product_value, snapshot_value):
        return product_value if product_value is not None else snapshot_value

    fba_available = pick(product.afn_fulfillable_quantity, snap.fba_available if snap else None)
    fba_reserved = pick(product.afn_reserved_quantity, snap.fba_reserved if snap else None)
    local_stock = pick(product.quantity, snap.local_stock if snap else None)
    fba_inbound_values = (
        _safe_int(product.afn_inbound_shipped_quantity),
        _safe_int(product.afn_inbound_working_quantity),
        _safe_int(product.afn_inbound_receiving_quantity),
    )
    if any(value is not None for value in fba_inbound_values):
        fba_inbound = sum(value or 0 for value in fba_inbound_values)
    else:
        fba_inbound = (
            (_safe_int(snap.fba_inbound) or 0) + (_safe_int(snap.fba_inbound_shipped) or 0)
            if snap is not None
            else None
        )
    purchase_on_order = pick(
        product.purchase_on_order,
        snap.purchase_on_order if snap else None,
    )
    fba_fc_transfers = _safe_int(product.reserved_fc_transfers) or 0

    # 与普通分析的可用库存口径保持一致。
    inventory_parts = (
        fba_available,
        fba_reserved,
        fba_inbound,
        fba_fc_transfers,
        local_stock,
        purchase_on_order,
    )
    current_inventory = (
        sum(_safe_int(value) or 0 for value in inventory_parts)
        if any(value is not None for value in inventory_parts)
        else None
    )
    transit_parts = (fba_inbound, purchase_on_order)
    in_transit_total = (
        sum(_safe_int(value) or 0 for value in transit_parts)
        if any(value is not None for value in transit_parts)
        else None
    )
    return {
        "fba_available": _safe_int(fba_available),
        "fba_reserved": _safe_int(fba_reserved),
        "fba_fc_transfers": fba_fc_transfers,
        "local_stock": _safe_int(local_stock),
        "fba_inbound": _safe_int(fba_inbound),
        "purchase_on_order": _safe_int(purchase_on_order),
        "current_inventory": current_inventory,
        "in_transit_total": in_transit_total,
        "snapshot_date": snap.snapshot_date.isoformat() if snap else None,
    }


async def _resolve_listing_cycle(
    product: Product,
    session: AsyncSession,
    today: date,
) -> tuple[str | None, object | None]:
    if (
        getattr(product, "analysis_mode", None) == "long_term"
        or (product.product_type or "").strip() == "长期产品"
    ):
        return None, None
    festival = await resolve_festival(product, session)
    if not festival:
        return None, None
    festival_name = await match_festival_name(festival, session)
    if not festival_name:
        return None, None
    records = (await session.execute(
        select(FestivalCalendar).where(
            FestivalCalendar.festival == festival_name,
            FestivalCalendar.festival_year.in_(festival_year_candidates(today)),
        )
    )).scalars().all()
    return festival_name, choose_listing_cycle(records, today)


async def _hide_rows(session: AsyncSession, asin: str, today: date) -> None:
    await session.execute(
        update(OldProductAdvanceAddResult)
        .where(
            OldProductAdvanceAddResult.asin == asin,
            OldProductAdvanceAddResult.calc_date == today,
            OldProductAdvanceAddResult.visible.is_(True),
        )
        .values(visible=False)
    )


async def is_advance_add_excluded(session: AsyncSession, asin: str) -> bool:
    return (await session.execute(
        select(OldProductAdvanceAddExclusion.id).where(
            OldProductAdvanceAddExclusion.asin == normalize_exclusion_asin(asin)
        )
    )).scalar_one_or_none() is not None


async def _hide_other_cycles(
    session: AsyncSession,
    asin: str,
    listing_date: date,
    today: date,
) -> None:
    await session.execute(
        update(OldProductAdvanceAddResult)
        .where(
            OldProductAdvanceAddResult.asin == asin,
            OldProductAdvanceAddResult.listing_date != listing_date,
            OldProductAdvanceAddResult.calc_date == today,
            OldProductAdvanceAddResult.visible.is_(True),
        )
        .values(visible=False)
    )


def _source_details(
    product: Product,
    festival_name: str,
    listing_date: date,
    current_cycle_start: date | None,
    current_cycle_end: date | None,
    previous_cycle_start: date | None,
    previous_cycle_end: date | None,
    history: dict,
    inventory: dict,
) -> dict:
    return {
        "当前待售周期": {
            "来源": "festival_calendar.listing_start～festival_end",
            "节日": festival_name,
            "上架开售日期": current_cycle_start.isoformat() if current_cycle_start else None,
            "节日结束日期": current_cycle_end.isoformat() if current_cycle_end else None,
            "周期口径": "上架开售日～节日结束日，首尾均包含",
        },
        "上一个周期": {
            "开始日期": previous_cycle_start.isoformat() if previous_cycle_start else None,
            "结束日期": previous_cycle_end.isoformat() if previous_cycle_end else None,
        },
        "上一个周期经营数据": {
            "来源": "领星经营利润报表 bd/profit/report/report/asin/list",
            "统计区间": (
                f"{previous_cycle_start.isoformat()}～{previous_cycle_end.isoformat()}"
                if previous_cycle_start and previous_cycle_end
                else None
            ),
            "月份": history.get("history_month_keys") or [],
            "总销量": history.get("last_year_sales"),
            "利润率": history.get("last_year_profit_rate"),
            "口径": "经营利润报表 grossRate（官方毛利率）",
        },
        "Listing评分": {
            "来源": "products.stars",
            "原始值": product.stars,
        },
        "库存": {
            "来源": "products为主，最新inventory_snapshots补充缺失项",
            "快照日期": inventory.get("snapshot_date"),
            "FBA可售": inventory.get("fba_available"),
            "FBA预留": inventory.get("fba_reserved"),
            "FBA在途": inventory.get("fba_inbound"),
            "待调仓": inventory.get("fba_fc_transfers"),
            "本地仓库": inventory.get("local_stock"),
            "采购待到货": inventory.get("purchase_on_order"),
            "公式扣减库存": (
                "FBA可售+FBA预留+FBA在途+待调仓+本地仓库+采购待到货"
            ),
            "在途库存参与公式扣减": True,
        },
        "首批加订状态": {
            "判定口径": "其中在途 > 0",
            "其中在途": inventory.get("in_transit_total"),
            "是否已完成首批加订": bool((inventory.get("in_transit_total") or 0) > 0),
            "最终建议量规则": (
                "其中在途已有数量，最终建议量固定为0"
                if (inventory.get("in_transit_total") or 0) > 0
                else "按首批建议量扣减当前可用库存"
            ),
        },
        "箱规": {
            "来源": "products.box_quantity",
            "单箱数量": product.box_quantity,
        },
    }


async def _upsert_result(
    session: AsyncSession,
    product: Product,
    festival_name: str,
    listing_record,
    today: date,
    current_cycle_start: date | None,
    current_cycle_end: date | None,
    previous_cycle_start: date | None,
    previous_cycle_end: date | None,
    history: dict,
    inventory: dict,
    box_quantity: int | None,
) -> OldProductAdvanceAddResult:
    listing_date = _as_date(listing_record.listing_start)
    days_until_listing = (listing_date - today).days
    decision_key, title, visible = classify_profit_rate(history["last_year_profit_rate"])
    quantities = calculate_add_quantities(
        history["last_year_sales"],
        box_quantity,
        inventory["current_inventory"],
        inventory["in_transit_total"],
    )
    if decision_key == "blocked":
        quantities["final_add_qty"] = 0
    issues = build_data_issues(
        history, inventory, product.stars, box_quantity, visible
    )
    row = (await session.execute(
        select(OldProductAdvanceAddResult).where(
            OldProductAdvanceAddResult.asin == product.asin,
            OldProductAdvanceAddResult.listing_date == listing_date,
            OldProductAdvanceAddResult.calc_date == today,
        )
    )).scalar_one_or_none()
    if row is None:
        row = OldProductAdvanceAddResult(
            asin=product.asin,
            listing_date=listing_date,
        )
        session.add(row)

    cycle_metrics_changed = (
        row.last_year_sales != history["last_year_sales"]
        or row.last_year_profit_rate != history["last_year_profit_rate"]
        or row.last_year_sales_amount != history["last_year_sales_amount"]
        or row.last_year_gross_profit != history["last_year_gross_profit"]
    )
    row.product_name = product.product_name
    row.product_stage = product.product_stage
    row.festival_name = festival_name
    row.calc_date = today
    row.analysis_year = previous_cycle_start.year if previous_cycle_start else listing_date.year
    row.days_until_listing = days_until_listing
    row.history_months = history["history_months"]
    row.history_month_keys = json.dumps(history["history_month_keys"], ensure_ascii=False)
    row.last_year_sales = history["last_year_sales"]
    row.last_year_sales_amount = history["last_year_sales_amount"]
    row.last_year_gross_profit = history["last_year_gross_profit"]
    row.last_year_profit_rate = history["last_year_profit_rate"]
    row.last_year_ad_spend = history["last_year_ad_spend"]
    row.last_year_ad_sales = history["last_year_ad_sales"]
    row.last_year_acos = history["last_year_acos"]
    row.listing_rating = _safe_float(product.stars)
    row.fba_available = inventory["fba_available"]
    row.fba_reserved = inventory["fba_reserved"]
    row.fba_fc_transfers = inventory["fba_fc_transfers"]
    row.local_stock = inventory["local_stock"]
    row.fba_inbound = inventory["fba_inbound"]
    row.purchase_on_order = inventory["purchase_on_order"]
    row.current_inventory = inventory["current_inventory"]
    row.in_transit_total = inventory["in_transit_total"]
    row.box_quantity = _safe_int(box_quantity)
    row.base_add_qty = quantities["base_add_qty"]
    row.first_add_qty = quantities["first_add_qty"]
    row.final_add_qty = quantities["final_add_qty"]
    row.decision_key = decision_key
    row.decision_title = title
    row.visible = visible
    row.data_issues = json.dumps(issues, ensure_ascii=False)
    row.source_details = json.dumps(
        _source_details(
            product,
            festival_name,
            listing_date,
            current_cycle_start,
            current_cycle_end,
            previous_cycle_start,
            previous_cycle_end,
            history,
            inventory,
        ),
        ensure_ascii=False,
    )
    if decision_key == "blocked":
        row.ai_status = "skipped"
        row.ai_analysis = None
        row.ai_risks = None
        row.ai_confidence = None
        row.ai_model = None
        row.ai_evaluation_id = None
        row.ai_generated_at = None
    elif cycle_metrics_changed:
        row.ai_status = "none"
        row.ai_analysis = None
        row.ai_risks = None
        row.ai_confidence = None
        row.ai_model = None
        row.ai_evaluation_id = None
        row.ai_generated_at = None
    await session.flush()
    return row


def result_to_payload(row: OldProductAdvanceAddResult | None) -> dict | None:
    if row is None:
        return None

    def load_json(value):
        if not value:
            return None
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return value

    source_details = load_json(row.source_details) or {}
    previous_cycle = source_details.get("上一个周期") or source_details.get("上一周期") or {}
    in_transit_total = _safe_int(row.in_transit_total)
    first_batch_completed_by_in_transit = bool(
        in_transit_total is not None and in_transit_total > 0
    )
    final_add_qty = 0 if first_batch_completed_by_in_transit else row.final_add_qty
    return {
        "id": row.id,
        "asin": row.asin,
        "product_name": row.product_name,
        "product_stage": row.product_stage,
        "festival_name": row.festival_name,
        "calc_date": row.calc_date.isoformat() if row.calc_date else None,
        "analysis_year": row.analysis_year,
        "listing_date": row.listing_date.isoformat() if row.listing_date else None,
        "days_until_listing": row.days_until_listing,
        "decision": {
            "key": row.decision_key,
            "title": row.decision_title,
            "label": DECISION_LABELS.get(row.decision_key, "-"),
            "visible": row.visible,
        },
        "history": {
            "period_start": previous_cycle.get("开始日期"),
            "period_end": previous_cycle.get("结束日期"),
            "months": row.history_months,
            "month_keys": load_json(row.history_month_keys),
            "sales": row.last_year_sales,
            "sales_amount": row.last_year_sales_amount,
            "gross_profit": row.last_year_gross_profit,
            "profit_rate": row.last_year_profit_rate,
            "ad_spend": row.last_year_ad_spend,
            "ad_sales": row.last_year_ad_sales,
            "acos": row.last_year_acos,
        },
        "listing_rating": row.listing_rating,
        "inventory": {
            "fba_available": row.fba_available,
            "fba_reserved": row.fba_reserved,
            "fba_fc_transfers": row.fba_fc_transfers,
            "local_stock": row.local_stock,
            "current_inventory": row.current_inventory,
            "fba_inbound": row.fba_inbound,
            "purchase_on_order": row.purchase_on_order,
            "in_transit_total": in_transit_total,
        },
        "quantity": {
            "box_quantity": row.box_quantity,
            "base_add_qty": row.base_add_qty,
            "first_add_qty": row.first_add_qty,
            "final_add_qty": final_add_qty,
            "first_batch_completed_by_in_transit": first_batch_completed_by_in_transit,
        },
        "data_issues": load_json(row.data_issues) or [],
        "source_details": source_details,
        "ai": {
            "status": row.ai_status,
            "analysis": row.ai_analysis,
            "risks": load_json(row.ai_risks) or [],
            "confidence": row.ai_confidence,
            "model": row.ai_model,
            "evaluation_id": row.ai_evaluation_id,
            "generated_at": row.ai_generated_at.isoformat() if row.ai_generated_at else None,
        },
    }


async def get_visible_result(
    session: AsyncSession,
    asin: str,
    today: date | None = None,
) -> OldProductAdvanceAddResult | None:
    today = today or date.today()
    return (await session.execute(
        select(OldProductAdvanceAddResult)
        .where(
            OldProductAdvanceAddResult.asin == asin,
            OldProductAdvanceAddResult.visible.is_(True),
            OldProductAdvanceAddResult.calc_date == today,
            OldProductAdvanceAddResult.listing_date >= today,
        )
        .order_by(
            OldProductAdvanceAddResult.listing_date,
            OldProductAdvanceAddResult.calc_date.desc(),
        )
        .limit(1)
    )).scalar_one_or_none()


async def get_daily_advance_add_summary(
    session: AsyncSession,
    asins: Iterable[str] | None = None,
    today: date | None = None,
) -> dict:
    """日报统计当日可见的独立提前加订结果。"""
    today = today or date.today()
    query = (
        select(
            OldProductAdvanceAddResult.decision_key,
            OldProductAdvanceAddResult.visible,
            func.count(OldProductAdvanceAddResult.id),
        )
        .where(
            OldProductAdvanceAddResult.calc_date == today,
            OldProductAdvanceAddResult.listing_date >= today,
        )
        .group_by(
            OldProductAdvanceAddResult.decision_key,
            OldProductAdvanceAddResult.visible,
        )
    )
    if asins is not None:
        values = list(asins)
        if not values:
            return {
                "total": 0,
                "purchase": 0,
                "observe": 0,
                "data_missing": 0,
                "blocked": 0,
            }
        query = query.where(OldProductAdvanceAddResult.asin.in_(values))
    rows = (await session.execute(query)).all()
    summary = {
        "total": 0,
        "purchase": 0,
        "observe": 0,
        "data_missing": 0,
        "blocked": 0,
    }
    for decision_key, visible, count in rows:
        key = str(decision_key or "")
        if key in summary:
            summary[key] += int(count or 0)
        if visible:
            summary["total"] += int(count or 0)
    return summary


async def list_advance_add_results(
    session: AsyncSession,
    *,
    analysis_date: date,
    decision_keys: Iterable[str] | None = None,
    keyword: str | None = None,
    festival_name: str | None = None,
    product_level: str | None = None,
    operator: str | None = None,
    asins: Iterable[str] | None = None,
    skip: int = 0,
    limit: int = 200,
) -> dict:
    """按分析日期返回可见的老品提前加订明细与分类汇总。"""
    keys = {str(key) for key in (decision_keys or []) if key in DECISION_LABELS}
    query = (
        select(
            OldProductAdvanceAddResult,
            Product.product_level,
            Product.primary_operator,
            Product.operator,
            Product.category,
        )
        .join(Product, Product.asin == OldProductAdvanceAddResult.asin)
        .where(
            OldProductAdvanceAddResult.calc_date == analysis_date,
            OldProductAdvanceAddResult.visible.is_(True),
            OldProductAdvanceAddResult.listing_date >= analysis_date,
            OldProductAdvanceAddResult.days_until_listing.between(
                1, TRIGGER_WINDOW_DAYS
            ),
            Product.status.is_(True),
        )
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.where(
            OldProductAdvanceAddResult.asin.ilike(like)
            | OldProductAdvanceAddResult.product_name.ilike(like)
        )
    if festival_name:
        query = query.where(OldProductAdvanceAddResult.festival_name == festival_name)
    if product_level:
        query = query.where(Product.product_level == product_level)
    if operator:
        like = f"%{operator.strip()}%"
        query = query.where(Product.primary_operator.ilike(like) | Product.operator.ilike(like))
    if asins is not None:
        asin_values = list(asins)
        if not asin_values:
            return {
                "analysis_date": analysis_date.isoformat(),
                "summary": {
                    "total": 0,
                    "purchase": 0,
                    "observe": 0,
                    "data_missing": 0,
                    "blocked": 0,
                },
                "total": 0,
                "items": [],
            }
        query = query.where(OldProductAdvanceAddResult.asin.in_(asin_values))

    rows = (await session.execute(
        query.order_by(
            OldProductAdvanceAddResult.days_until_listing,
            OldProductAdvanceAddResult.asin,
        )
    )).all()
    row_asins = {row.asin for row, *_ in rows}
    excluded_asins = set((await session.execute(
        select(OldProductAdvanceAddExclusion.asin).where(
            OldProductAdvanceAddExclusion.asin.in_(row_asins)
        )
    )).scalars().all()) if row_asins else set()

    summary = {
        "total": 0,
        "purchase": 0,
        "observe": 0,
        "data_missing": 0,
        "blocked": 0,
    }
    filtered = []
    for row, level, primary_operator, operator_value, category in rows:
        key = str(row.decision_key or "")
        if key in summary:
            summary[key] += 1
        summary["total"] += 1
        if keys and key not in keys:
            continue
        payload = result_to_payload(row) or {}
        payload.update({
            "product_level": level,
            "primary_operator": primary_operator,
            "operator": operator_value,
            "category": category,
            "is_excluded": row.asin in excluded_asins,
        })
        filtered.append(payload)

    priority = {"purchase": 0, "observe": 1, "data_missing": 2, "blocked": 3}
    filtered.sort(key=lambda item: (
        priority.get((item.get("decision") or {}).get("key"), 9),
        item.get("days_until_listing") if item.get("days_until_listing") is not None else 9999,
        item.get("asin") or "",
    ))
    total = len(filtered)
    return {
        "analysis_date": analysis_date.isoformat(),
        "summary": summary,
        "total": total,
        "items": filtered[skip:skip + limit],
    }


async def get_advance_add_purchase_reminders(
    session: AsyncSession,
    analysis_date: date,
) -> dict:
    """读取当天建议采购项，并补充负责人飞书 UID，供定时消息使用。"""
    result = await list_advance_add_results(
        session,
        analysis_date=analysis_date,
        decision_keys=["purchase"],
        limit=5000,
    )
    items = result.get("items") or []
    operator_names = {
        clean_operator_name(
            item.get("primary_operator") or item.get("operator") or ""
        )
        for item in items
    }
    operator_names.discard("")
    uid_map: dict[str, str] = {}
    if operator_names:
        rows = (await session.execute(
            select(Operator.name, Operator.feishu_user_id).where(
                Operator.name.in_(operator_names),
                Operator.status.is_(True),
            )
        )).all()
        uid_map = {
            clean_operator_name(name): uid
            for name, uid in rows
            if clean_operator_name(name) and uid
        }
    for item in items:
        name = clean_operator_name(
            item.get("primary_operator") or item.get("operator") or ""
        )
        item["notify_operator"] = name or None
        item["feishu_user_id"] = uid_map.get(name)
    return result


async def refresh_for_asin(
    session: AsyncSession,
    asin: str,
    today: date | None = None,
    *,
    generate_ai: bool = False,
    force_ai: bool = False,
    commit: bool = True,
) -> dict | None:
    """重新计算一个 ASIN 的提前加订结果。

    返回 ASIN 报告使用的结构化结果；未进入条件或产品不存在时返回 None。
    """
    today = today or date.today()
    asin = normalize_exclusion_asin(asin)
    if await is_advance_add_excluded(session, asin):
        await _hide_rows(session, asin, today)
        if commit:
            await session.commit()
        return None
    product = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if product is None or not product.status or product.product_stage != "老品":
        await _hide_rows(session, asin, today)
        if commit:
            await session.commit()
        return None

    festival_name, listing_record = await _resolve_listing_cycle(product, session, today)
    if festival_name is None or listing_record is None:
        await _hide_rows(session, asin, today)
        if commit:
            await session.commit()
        return None

    inventory = await _load_inventory(product, session)
    listing_date = _as_date(listing_record.listing_start)
    current_cycle = advance_add_cycle_window(listing_record)
    current_cycle_start, current_cycle_end = current_cycle or (None, None)
    previous_record = await _load_previous_festival_record(session, listing_record)
    previous_cycle = previous_advance_add_cycle_window(
        listing_record,
        previous_record,
    )
    previous_cycle_start, previous_cycle_end = previous_cycle or (None, None)
    history = await _load_cycle_history(
        asin,
        session,
        previous_cycle_start,
        previous_cycle_end,
        listing_date,
        today,
    )
    await _hide_other_cycles(session, asin, listing_date, today)
    row = await _upsert_result(
        session,
        product,
        festival_name,
        listing_record,
        today,
        current_cycle_start,
        current_cycle_end,
        previous_cycle_start,
        previous_cycle_end,
        history,
        inventory,
        _safe_int(product.box_quantity),
    )

    should_generate_ai = (
        generate_ai
        and row.visible
        and row.decision_key in ("purchase", "observe")
        and (
            force_ai
            or (row.ai_status != "success" and (ai_eval.ai_enabled() or row.ai_status == "none"))
        )
    )
    if should_generate_ai:
        ai_result = await ai_eval.generate_old_product_advance_add_ai(
            asin,
            result_to_payload(row),
            session,
            evaluation_date=today,
            commit=commit,
        )
        row.ai_status = ai_result.get("status") or "failed"
        row.ai_analysis = ai_result.get("analysis")
        row.ai_risks = json.dumps(ai_result.get("risks") or [], ensure_ascii=False)
        row.ai_confidence = ai_result.get("confidence")
        row.ai_model = ai_result.get("model")
        row.ai_evaluation_id = ai_result.get("evaluation_id")
        row.ai_generated_at = (
            datetime.now()
            if ai_result.get("status") in ("success", "fallback")
            else None
        )
    if commit:
        await session.commit()
    return result_to_payload(row)


async def get_advance_add_management(
    session: AsyncSession,
    analysis_date: date,
) -> dict:
    """返回当前可见 ASIN 和排除名单，用于提前加订管理页。"""
    current = await list_advance_add_results(
        session,
        analysis_date=analysis_date,
        limit=5000,
    )
    rows = (await session.execute(
        select(
            OldProductAdvanceAddExclusion,
            Product.product_name,
            Product.festival,
            Product.primary_operator,
        )
        .outerjoin(Product, Product.asin == OldProductAdvanceAddExclusion.asin)
        .order_by(OldProductAdvanceAddExclusion.created_at.desc())
    )).all()
    current_items = [
        {
            "asin": item.get("asin"),
            "product_name": item.get("product_name"),
            "festival_name": item.get("festival_name"),
            "listing_date": item.get("listing_date"),
            "days_until_listing": item.get("days_until_listing"),
            "decision": item.get("decision"),
            "primary_operator": item.get("primary_operator"),
            "product_level": item.get("product_level"),
            "is_excluded": bool(item.get("is_excluded")),
        }
        for item in current.get("items") or []
    ]
    exclusion_items = [
        {
            "id": row.id,
            "asin": row.asin,
            "product_name": product_name,
            "festival_name": festival_name,
            "primary_operator": primary_operator,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row, product_name, festival_name, primary_operator in rows
    ]
    return {
        "analysis_date": analysis_date.isoformat(),
        "current_count": len(current_items),
        "exclusion_count": len(exclusion_items),
        "current_items": current_items,
        "exclusion_items": exclusion_items,
    }


async def add_advance_add_exclusions(
    session: AsyncSession,
    asins: Iterable[str],
) -> dict:
    """批量加入排除名单；重复 ASIN 幂等跳过。"""
    normalized = list(dict.fromkeys(normalize_exclusion_asin(asin) for asin in asins))
    existing = set((await session.execute(
        select(OldProductAdvanceAddExclusion.asin).where(
            OldProductAdvanceAddExclusion.asin.in_(normalized)
        )
    )).scalars().all()) if normalized else set()
    added = []
    for asin in normalized:
        if asin in existing:
            continue
        session.add(OldProductAdvanceAddExclusion(asin=asin))
        added.append(asin)
    await session.commit()
    return {
        "added": added,
        "skipped": [asin for asin in normalized if asin in existing],
        "total_submitted": len(normalized),
    }


async def delete_advance_add_exclusion(
    session: AsyncSession,
    asin: str,
) -> bool:
    normalized = normalize_exclusion_asin(asin)
    result = await session.execute(
        select(OldProductAdvanceAddExclusion).where(
            OldProductAdvanceAddExclusion.asin == normalized
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        return False
    await session.delete(row)
    await session.commit()
    return True


async def scan_old_product_advance_add(
    today: date | None = None,
    *,
    generate_ai: bool = True,
    concurrency: int = 2,
) -> dict:
    """扫描所有老品；只对进入90天窗口的产品生成独立结果。"""
    today = today or date.today()
    stats = {
        "total": 0,
        "triggered": 0,
        "purchase": 0,
        "observe": 0,
        "data_missing": 0,
        "blocked": 0,
        "errors": [],
    }
    async with async_session_factory() as session:
        asins = [
            row[0] for row in (await session.execute(
                select(Product.asin).where(
                    Product.status.is_(True),
                    Product.product_stage == "老品",
                    Product.festival.isnot(None),
                    Product.festival != "",
                ).order_by(Product.asin)
            )).all()
        ]
        prefetch_stats = await prefetch_existing_cycle_metrics(session, today)
    stats["total"] = len(asins)
    stats["profit_prefetch"] = prefetch_stats
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def one(asin: str) -> None:
        async with semaphore:
            try:
                async with async_session_factory() as session:
                    payload = await refresh_for_asin(
                        session, asin, today, generate_ai=generate_ai
                    )
                if payload is None or not payload["decision"]["visible"]:
                    return
                stats["triggered"] += 1
                key = payload["decision"]["key"]
                if key in stats:
                    stats[key] += 1
            except Exception as exc:  # noqa: BLE001
                logger.exception("[%s] 老品提前加订计算失败", asin)
                stats["errors"].append({"asin": asin, "error": str(exc)[:300]})

    await asyncio.gather(*(one(asin) for asin in asins))
    logger.info("老品季节性提前加订扫描完成: %s", stats)
    return stats
