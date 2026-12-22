# -*- coding: utf-8 -*-
"""领星经营利润报表毛利率抓取脚本（bd/profit/report/report/asin/list 网页API）

数据源：领星 经营利润报表 API bd/profit/report/report/asin/list（经「领星 API 服务站」转发，登录态由服务端注入）
功能：按「截止日往前 30 天」的滚动窗口抓取全部 ASIN 的汇总毛利率，写入 profit_report_stats 表。
      例：截止日 2026-10-20 → startDate=2026-09-20、endDate=2026-10-20。
  - 需求口径：data.records.asins 对应系统 ASIN，data.records.grossRate 即毛利率（0~1，如 0.3806=38.06%）。
  - profit_rate 主来源：backfill_products_profit_rate 把报表毛利率回填到 products.profit_rate（每日执行）。
  - 分页：接口用 offset/length（非 page/pageSize），服务站 auto_pagination 一次拉全量。
  - 幂等：按 stat_date 先删旧数据再全量写入（每天完整数据入库，每天更新）。
  - 整条原始响应 raw_data 兜底（保证不丢字段）。

用法:
    python scripts/sync_profit_report.py                                # 默认今天，近30天滚动窗口
    python scripts/sync_profit_report.py --date 2026-10-20              # 指定截止日，近30天窗口
    python scripts/sync_profit_report.py --days 60                      # 自定义窗口天数
    python scripts/sync_profit_report.py --start 2026-09-01 --end 2026-09-03   # 区间逐日回填
    python scripts/sync_profit_report.py --dry-run --date 2026-10-20   # 只抓取不写库
    python scripts/sync_profit_report.py --backfill-products           # 抓取后回填 products.profit_rate（主来源）
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import date, timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
load_dotenv()

from sqlalchemy import delete, select

from app.database import async_session_factory
from app.models.product import Product
from app.models.profit_report_stat import ProfitReportStat
from app.services.lx_station import station_proxy
from app.services.station_registry import ROUTE_PROFIT_REPORT
from app.services.raw_store import collect_raw, flush_raw

API_URL = "https://gw.lingxingerp.com/bd/profit/report/report/asin/list"
PAGE_SIZE = 100       # 接口每页条数（length），auto_pagination 翻页步长
SEQ_START = 1         # req_time_sequence 序号
PROFIT_WINDOW_DAYS = 30  # 毛利率滚动统计窗口（含截止日往前 30 天）

# 默认公司/市场参数（用户提供的网页接口参数）
DEFAULT_MIDS = [1]
DEFAULT_SIDS = []


def _build_payload(start_date: str, end_date: str, offset: int, length: int, seq: int,
                   mids: list | None = None, sids: list | None = None) -> dict:
    """按用户提供的接口参数构造请求体（startDate~endDate 区间汇总）"""
    return {
        "startDate": start_date,
        "endDate": end_date,
        "offset": offset,
        "length": length,
        "mids": mids if mids is not None else DEFAULT_MIDS,
        "sids": sids if sids is not None else DEFAULT_SIDS,
        "currencyCode": "",
        "cids": [],
        "bids": [],
        "principalUids": [],
        "productDeveloperUids": [],
        "searchField": "asin",
        "searchValue": [],
        "sortField": "grossProfit",
        "sortType": "desc",
        "isDisplayByDate": "",
        "version": "",
        "listingTagIds": [],
        "isMonthly": False,
        "orderStatus": "Disbursed",
        "transactionStatus": [],
        "req_time_sequence": f"/bd/profit/report/report/asin/list$${seq}",
    }


def fetch_all_records(start_date: str, end_date: str | None = None, page_size: int = PAGE_SIZE,
                      mids: list | None = None, sids: list | None = None,
                      station_route: str = ROUTE_PROFIT_REPORT) -> list[dict]:
    """经领星 API 服务站拉取指定区间全部经营利润报表记录（auto_pagination）

    服务端自动注入登录态；data 即扁平记录列表（每条含 asins/grossRate/...）。
    """
    end_date = end_date or start_date
    payload = _build_payload(start_date, end_date, 0, page_size, SEQ_START, mids, sids)
    resp = station_proxy(
        url=API_URL,
        body=payload,
        auto_pagination=True,
        station_route=station_route,
    )
    collect_raw("profit_report", resp, url=API_URL, method="POST", params=payload)
    if not resp.get("success"):
        raise RuntimeError(f"服务站[经营利润报表]调用失败: {resp.get('message')}")
    return [it for it in (resp.get("data") or []) if isinstance(it, dict)]


def _to_float(v):
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _to_int(v):
    if v is None or v == "":
        return None
    try:
        return int(float(str(v).replace(",", "").strip()))
    except (TypeError, ValueError):
        return None


def _extract(item: dict, window_start: str | None = None, window_end: str | None = None) -> dict:
    """单条记录 → 全字段落库（标量字段 + raw_data）

    raw_data 额外写入窗口起止日，便于区分历史单日数据与当前近30天滚动数据。
    """
    raw_data = dict(item)
    if window_start:
        raw_data["_window_start"] = window_start
    if window_end:
        raw_data["_window_end"] = window_end
    return {
        "asin": item.get("asins") or item.get("asin"),
        "gross_rate": _to_float(item.get("grossRate")),
        "gross_profit": _to_float(item.get("grossProfit")),
        "roi": _to_float(item.get("roi")),
        "sales_quantity": _to_int(item.get("totalSalesQuantity")),
        "sales_amount": _to_float(item.get("totalSalesAmount")),
        "ads_cost": _to_float(item.get("totalAdsCost")),
        "fba_delivery_fee": _to_float(item.get("totalFbaDeliveryFee")),
        "platform_fee": _to_float(item.get("platformFee")),
        "raw_data": json.dumps(raw_data, ensure_ascii=False, default=str),
    }


def _window_start(end_date: date, days: int = PROFIT_WINDOW_DAYS) -> date:
    """滚动窗口起始日：截止日往前 days 天（10-20 → 09-20）"""
    return end_date - timedelta(days=int(days))


async def sync_profit_window(as_of: str | None = None, days: int = PROFIT_WINDOW_DAYS,
                             dry_run: bool = False, page_size: int = PAGE_SIZE,
                             mids: list | None = None, sids: list | None = None) -> dict:
    """抓取截止日往前 N 天的 ASIN 汇总毛利率并落库（默认近30天）

    stat_date 存窗口截止日，便于 backfill_products_profit_rate 取最新窗口。
    """
    end_d = date.fromisoformat(as_of) if as_of else date.today()
    start_d = _window_start(end_d, days)
    start_s, end_s = start_d.isoformat(), end_d.isoformat()
    stats = {
        "window_start": start_s, "window_end": end_s, "window_days": int(days),
        "total": 0, "pages": 0, "written": 0, "skipped_empty": 0, "errors": [],
    }
    records = []

    try:
        lst = await asyncio.to_thread(
            fetch_all_records, start_s, end_s, page_size, mids, sids
        )
    except Exception as e:  # noqa: BLE001
        print(f"[ERROR] {start_s}~{end_s} 抓取失败: {e}")
        stats["errors"].append(str(e))
        lst = []

    stats["pages"] = 1
    stats["total"] = len(lst)
    print(f"  {start_s}~{end_s}: {len(lst)} 条")

    for item in lst:
        ext = _extract(item, start_s, end_s)
        if not ext["asin"]:
            stats["skipped_empty"] += 1
            continue
        ext["stat_date"] = end_d
        records.append(ext)

    if dry_run:
        print(f"\n[dry-run] 共抓取 {stats['total']} 条（未写库）")
        return stats

    # 抓取失败/空结果时保留上一版数据，避免一次接口异常把当日利润口径清空
    if stats["errors"] or not records:
        if not stats["errors"]:
            stats["errors"].append("未获取到利润报表记录，保留旧数据")
        print(f"\n[WARN] 未写入 profit_report_stats：{stats['errors'][-1]}")
        return stats

    # 同一截止日幂等覆盖：每天只保留一份该 ASIN 的滚动窗口汇总
    session = async_session_factory()
    try:
        async with session:
            await session.execute(
                delete(ProfitReportStat).where(ProfitReportStat.stat_date == end_d)
            )
            for rec in records:
                session.add(ProfitReportStat(**rec))
            await session.commit()
            stats["written"] = len(records)
            print(f"\n已写入 profit_report_stats {len(records)} 条（{start_s}~{end_s}）")
    finally:
        await session.close()
    await flush_raw()
    return stats


async def sync_profit_report(stat_date: str, dry_run: bool = False, page_size: int = PAGE_SIZE,
                             mids: list | None = None, sids: list | None = None) -> dict:
    """【历史单日模式】抓取指定日期全部 ASIN 经营利润报表并落库

    当前生产流程使用 sync_profit_window；本函数仅保留给历史数据补录/排查。
    stat_date: 统计单日（YYYY-MM-DD）
    dry_run: 只抓取不写库
    幂等：按 stat_date 先删旧数据再全量写入（每天完整数据入库，每天更新）
    """
    stats = {"date": stat_date, "total": 0, "pages": 0, "written": 0,
             "skipped_empty": 0, "errors": []}
    records = []

    try:
        lst = await asyncio.to_thread(fetch_all_records, stat_date, stat_date,
                                      page_size, mids, sids)
    except Exception as e:  # noqa: BLE001
        print(f"[ERROR] {stat_date} 抓取失败: {e}")
        stats["errors"].append(str(e))
        lst = []
    stats["pages"] = 1
    stats["total"] = len(lst)
    print(f"  {stat_date}: {len(lst)} 条")

    for item in lst:
        ext = _extract(item)
        if not ext["asin"]:
            stats["skipped_empty"] += 1
            continue
        ext["stat_date"] = date.fromisoformat(stat_date)
        records.append(ext)

    if dry_run:
        print(f"\n[dry-run] 共抓取 {stats['total']} 条（未写库）")
        return stats

    if stats["errors"] or not records:
        if not stats["errors"]:
            stats["errors"].append("未获取到利润报表记录，保留旧数据")
        print(f"\n[WARN] 未写入 profit_report_stats：{stats['errors'][-1]}")
        return stats

    # 幂等落库：同一统计日期先删旧数据，再全量写入
    session = async_session_factory()
    d = date.fromisoformat(stat_date)
    try:
        async with session:
            await session.execute(
                delete(ProfitReportStat).where(ProfitReportStat.stat_date == d)
            )
            for rec in records:
                session.add(ProfitReportStat(**rec))
            await session.commit()
            stats["written"] = len(records)
            print(f"\n已写入 profit_report_stats {len(records)} 条（{stat_date}）")
    finally:
        await session.close()
    await flush_raw()
    return stats


async def sync_range(start: str, end: str, dry_run: bool = False, page_size: int = PAGE_SIZE,
                     mids: list | None = None, sids: list | None = None) -> dict:
    """区间逐日回填（start ~ end，含首尾），每天全量入库"""
    total_rows = 0
    day = date.fromisoformat(start)
    end_d = date.fromisoformat(end)
    errors = []
    while day <= end_d:
        stats = await sync_profit_report(day.isoformat(), dry_run=dry_run,
                                         page_size=page_size, mids=mids, sids=sids)
        total_rows += stats.get("written", 0)
        if stats.get("errors"):
            errors.extend(stats["errors"])
        day += timedelta(days=1)
    return {"start": start, "end": end, "written": total_rows, "errors": errors}


async def backfill_products_profit_rate(as_of: str | None = None, dry_run: bool = False) -> dict:
    """把经营利润报表毛利率回填到 products.profit_rate（profit_rate 的主要来源）

    只读取指定截止日（默认今天）的近30天滚动窗口 gross_rate 覆盖写入；
    当日窗口缺失的 ASIN 清空旧值，让评分回退成本表口径，避免继续沿用历史单日毛利率。
    """
    target = date.fromisoformat(as_of) if as_of else date.today()
    stats = {"as_of": target.isoformat(), "scanned": 0, "updated": 0, "cleared": 0}
    session = async_session_factory()
    try:
        async with session:
            rows = (await session.execute(
                select(ProfitReportStat.asin, ProfitReportStat.gross_rate).where(
                    ProfitReportStat.stat_date == target,
                    ProfitReportStat.gross_rate.isnot(None),
                )
            )).all()
            mapping = {a: g for a, g in rows if a and g is not None}
            stats["scanned"] = len(mapping)
            if dry_run or not mapping:
                print(f"[{'dry-run' if dry_run else 'backfill'}] 报表毛利率待回填 {len(mapping)} 个 ASIN")
                return stats
            products = (await session.execute(
                select(Product).where(Product.status == True).order_by(Product.asin)  # noqa: E712
            )).scalars().all()
            for p in products:
                g = mapping.get(p.asin)
                if g is None:
                    if p.profit_rate is not None:
                        p.profit_rate = None
                        stats["cleared"] += 1
                    continue
                p.profit_rate = g
                stats["updated"] += 1
            await session.commit()
            print(f"已回填 products.profit_rate {stats['updated']} 条、清空旧口径 "
                  f"{stats['cleared']} 条（经营利润报表 {target} 近30天窗口）")
    finally:
        await session.close()
    return stats


def main_cli():
    parser = argparse.ArgumentParser(description="领星经营利润报表近30天毛利率抓取")
    parser.add_argument("--date", type=str, default="", help="滚动窗口截止日 YYYY-MM-DD（默认今天）")
    parser.add_argument("--days", type=int, default=PROFIT_WINDOW_DAYS, help="滚动窗口天数（默认30）")
    parser.add_argument("--start", type=str, default="", help="历史单日模式开始日期 YYYY-MM-DD（含）")
    parser.add_argument("--end", type=str, default="", help="历史单日模式结束日期 YYYY-MM-DD（含）")
    parser.add_argument("--page-size", type=int, default=PAGE_SIZE, help="每页条数（默认100）")
    parser.add_argument("--dry-run", action="store_true", help="只抓取不写库")
    parser.add_argument("--backfill-products", action="store_true",
                        help="抓取完成后把报表毛利率回填到 products.profit_rate（主来源）")
    args = parser.parse_args()

    import asyncio

    async def _run():
        as_of = args.date or date.today().isoformat()
        if args.start and args.end:
            print(f"历史单日区间回填: {args.start} ~ {args.end}, page_size={args.page_size}")
            result = await sync_range(args.start, args.end, args.dry_run, args.page_size)
        else:
            start = _window_start(date.fromisoformat(as_of), args.days).isoformat()
            print(f"抓取经营利润报表近{args.days}天: {start} ~ {as_of}, "
                  f"page_size={args.page_size}, dry_run={args.dry_run}")
            result = await sync_profit_window(
                as_of, days=args.days, dry_run=args.dry_run, page_size=args.page_size
            )
        if args.backfill_products:
            bf = await backfill_products_profit_rate(as_of, args.dry_run)
            print(f"products.profit_rate 回填: {bf}")
        print(f"\n结果: {result}")

    asyncio.run(_run())


if __name__ == "__main__":
    main_cli()
