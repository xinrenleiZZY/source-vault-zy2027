# -*- coding: utf-8 -*-
"""acos_30d 回填 —— 唯一来源：广告活动报表表 ad_campaign_stats

业务清洗规则（唯一口径）：
  取近 30 天广告活动报表（ad_campaign_stats 的最新统计区间）中该产品 ASIN 的所有数据行，
  按 ASIN 汇总全部广告活动，不按抓取时的当前状态过滤历史表现：

      acos_30d = Σ花费(spends) / Σ广告销售额(sales)      → 小数落库（0.2883 即 28.83%）

  空值处理：
    · Σ销售额 ≤ 0（有花费无销售额）→ 无法计算，置空；
    · 该 ASIN 无广告报表数据行 → 置空（清洗掉旧来源残留值），可用 --keep-missing 保留原值。
    · check_acos() 对空值按“达标放行”，因此置空不会误杀新品。

  保护：广告活动报表同步进行中（sync_logs 中 sync_type=ad_campaign 且 running）时默认跳过，
  避免用「已删+部分写入」的半截报表数据清洗 ACOS；报表同步结束后由任务串联触发或用 --force。

  本脚本不再使用 领星利润报表 / historical_monthly_stats / MCP 作为 ACOS 来源（唯一来源要求）。

用法:
    python -m scripts.sync_acos                 # 按规则重算并回填所有产品（含清理无数据的）
    python -m scripts.sync_acos --dry-run       # 只统计不写库
    python -m scripts.sync_acos --keep-missing  # 无广告报表数据的 ASIN 保留原值（不清空）
"""

import argparse
import asyncio
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import case, func, select

from app.database import async_session_factory
from app.models.ad_campaign_stat import AdCampaignStat
from app.models.product import Product
from app.models.sync_log import SyncLog
from app.services.raw_store import flush_raw

logger = logging.getLogger(__name__)

UPDATE_BATCH = 500          # 批量回填分片大小


def compute_acos(spends, sales) -> float | None:
    """ACOS = 花费 / 广告销售额，返回小数（0.2883 = 28.83%）；无有效分母返回 None"""
    try:
        s = float(spends or 0)
        a = float(sales or 0)
    except (TypeError, ValueError):
        return None
    if a <= 0 or s < 0:
        return None
    return round(s / a, 6)


def aggregate_acos(rows: list[dict]) -> dict[str, float]:
    """按 ASIN 汇总（行已按 enabled 过滤）→ {asin: acos}

    rows: [{"asin": str, "spends": float|None, "sales": float|None}, ...]
    """
    totals: dict[str, dict[str, float]] = {}
    for r in rows:
        asin = r.get("asin")
        if not asin:
            continue
        t = totals.setdefault(asin, {"spends": 0.0, "sales": 0.0})
        t["spends"] += float(r.get("spends") or 0)
        t["sales"] += float(r.get("sales") or 0)
    result: dict[str, float] = {}
    for asin, t in totals.items():
        acos = compute_acos(t["spends"], t["sales"])
        if acos is not None:
            result[asin] = acos
    return result


async def latest_period(session) -> tuple[date, date] | None:
    """取广告活动报表的最新统计区间（近30天窗口）"""
    row = (await session.execute(
        select(AdCampaignStat.period_start, AdCampaignStat.period_end)
        .order_by(AdCampaignStat.period_end.desc(), AdCampaignStat.period_start.desc())
        .limit(1)
    )).first()
    return (row[0], row[1]) if row else None


async def ad_campaign_sync_running(session, stale_minutes: int = 60) -> bool:
    """广告活动报表同步是否正在执行（查 sync_logs，跨进程有效）

    报表同步耗时约 7 分钟，中途 ad_campaign_stats 是「已删+部分写入」状态；
    此时复算 ACOS 会按半截数据清洗（大量 ASIN 被误清空），故默认跳过，等报表同步完成后再算。
    """
    recent = datetime.now() - timedelta(minutes=stale_minutes)
    row = (await session.execute(
        select(SyncLog.id).where(
            SyncLog.sync_type == "ad_campaign",
            SyncLog.status == "running",
            SyncLog.started_at >= recent,
        ).limit(1)
    )).first()
    return row is not None


async def fetch_asin_totals(session, period_start: date, period_end: date) -> list[dict]:
    """按 ASIN 汇总近30天全部状态广告活动的花费/销售额"""
    rows = (await session.execute(
        select(
            AdCampaignStat.asin,
            func.sum(AdCampaignStat.spends).label("spends"),
            func.sum(AdCampaignStat.sales).label("sales"),
        )
        .where(
            AdCampaignStat.period_start == period_start,
            AdCampaignStat.period_end == period_end,
            AdCampaignStat.is_summary.is_(False),
            AdCampaignStat.asin.isnot(None),
        )
        .group_by(AdCampaignStat.asin)
    )).all()
    return [{"asin": r.asin, "spends": r.spends, "sales": r.sales} for r in rows]


async def _apply_updates(session, mapping: dict[str, float]) -> int:
    """批量回填 products.acos_30d（按 asin 匹配）"""
    table = Product.__table__
    items = list(mapping.items())
    updated = 0
    for i in range(0, len(items), UPDATE_BATCH):
        chunk = items[i:i + UPDATE_BATCH]
        stmt = (
            table.update()
            .where(table.c.asin.in_([a for a, _ in chunk]))
            .values(acos_30d=case(*[(table.c.asin == a, v) for a, v in chunk], else_=None))
        )
        res = await session.execute(stmt)
        await session.commit()
        updated += res.rowcount or 0
    return updated


async def backfill(limit: int = 100000, offset: int = 0, all_: bool = False,
                   keep_missing: bool = False, dry_run: bool = False, force: bool = False) -> dict:
    """按唯一来源重算并回填 acos_30d

    说明：本函数对**所有产品**重算覆盖（all_/limit/offset 仅为兼容旧调用签名保留）。
    keep_missing=True 时，无广告报表数据的 ASIN 保留原值，不做清空。
    """
    stats: dict = {
        "source": "ad_campaign_stats", "period": None, "asins": 0, "no_sales": 0,
        "scanned": 0, "updated": 0, "cleared": 0, "no_data": 0, "failed": 0, "errors": [],
    }
    async with async_session_factory() as session:
        if not force and await ad_campaign_sync_running(session):
            stats["errors"].append("广告活动报表同步进行中，跳过本次 ACOS 回填（可用 force=True 强制执行）")
            logger.warning("广告活动报表同步进行中，跳过 ACOS 回填")
            return stats
        period = await latest_period(session)
        if period is None:
            stats["errors"].append("广告活动报表无数据（ad_campaign_stats 为空），跳过回填")
            return stats
        stats["period"] = f"{period[0].isoformat()} ~ {period[1].isoformat()}"

        rows = await fetch_asin_totals(session, period[0], period[1])
        stats["asins"] = len(rows)
        stats["no_sales"] = sum(1 for r in rows if compute_acos(r["spends"], r["sales"]) is None)
        mapping = aggregate_acos(rows)
        stats["scanned"] = len(mapping)

        product_asins = set((await session.execute(
            select(Product.asin).where(Product.asin.isnot(None))
        )).scalars().all())
        covered = sorted(set(mapping) & product_asins)
        missing = sorted(product_asins - set(mapping))
        stats["no_data"] = len(missing)

        if dry_run:
            stats["updated"] = 0
            print(f"[dry-run] 区间 {stats['period']}: 报表 ASIN {stats['asins']} 个，"
                  f"可算出 ACOS {stats['scanned']} 个（其中分母为0跳过 {stats['no_sales']}），"
                  f"命中产品 {len(covered)} 个，无数据待清理 {len(missing) if not keep_missing else 0} 个")
            return stats

        stats["updated"] = await _apply_updates(session, {a: mapping[a] for a in covered})
        if not keep_missing and missing:
            # 清理旧来源残留（含历史利润报表口径的脏值）
            cleared = 0
            for i in range(0, len(missing), UPDATE_BATCH):
                chunk = missing[i:i + UPDATE_BATCH]
                res = await session.execute(
                    Product.__table__.update()
                    .where(Product.__table__.c.asin.in_(chunk), Product.__table__.c.acos_30d.isnot(None))
                    .values(acos_30d=None)
                )
                cleared += res.rowcount or 0
                await session.commit()
            stats["cleared"] = cleared
    await flush_raw()
    return stats


def main():
    parser = argparse.ArgumentParser(description="acos_30d 回填（唯一来源：广告活动报表 ad_campaign_stats）")
    parser.add_argument("--limit", type=int, default=100000, help="兼容旧参数，当前全量回填")
    parser.add_argument("--offset", type=int, default=0, help="兼容旧参数，当前全量回填")
    parser.add_argument("--all", action="store_true", help="兼容旧参数，当前总是全量重算")
    parser.add_argument("--keep-missing", action="store_true",
                        help="无广告报表数据的 ASIN 保留原值（默认按唯一来源清空）")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写库")
    parser.add_argument("--force", action="store_true", help="广告活动报表同步进行中也强制执行")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    stats = asyncio.run(backfill(limit=args.limit, offset=args.offset, all_=args.all,
                                 keep_missing=args.keep_missing, dry_run=args.dry_run,
                                 force=args.force))
    print(f"来源=广告活动报表 | 区间 {stats['period']} | 报表 ASIN {stats['asins']} "
          f"| 回填 {stats['updated']} | 清空 {stats['cleared']} | 无数据 {stats['no_data']} "
          f"| 分母为0 {stats['no_sales']} | 失败 {stats['failed']}")
    for err in stats["errors"][:5]:
        print("  ERROR:", err)


if __name__ == "__main__":
    main()
