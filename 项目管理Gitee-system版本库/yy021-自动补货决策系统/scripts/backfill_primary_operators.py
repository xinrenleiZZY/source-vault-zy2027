# -*- coding: utf-8 -*-
"""回填产品负责人：listing 负责人的**主负责人**（第一段清洗）

口径（2026-10-16 用户确认）：
  1. 负责人来源 = listing（showOnline）该 ASIN 的**基础行**负责人：
     基础行按链路 A 口径取（在售优先 → 同在售取近30天销量大者，见 utils/asin_merge.py）；
  2. 主负责人 = 逗号分隔**第一段**清洗后返回：
     「赵玉筠1.3%,运营A班-赵玉筠,陈庆莹」→「赵玉筠」
     （去角色前缀、去尾部数字/百分比、去「已删除」，见 app/services/operator_sync.py）；
  3. 回填同时写 operator 与 primary_operator，保证列表展示列和历史兼容列一致；
     源文件没有可用负责人时，若库内 operator 已有值，则用它补齐 primary_operator；
  4. ERP「产品创建人」不再写负责人 —— 由 scripts/merge_product_sources.py 保证，
     创建人本身保留在 products.product_creator_realname。

用法：
  python -m scripts.backfill_primary_operators --dry-run   # 只统计不写库（默认）
  python -m scripts.backfill_primary_operators --apply     # 实际写库
"""

import argparse
import asyncio
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, or_, select, update

from app.database import async_session_factory
from app.models.product import Product
from app.services.operator_sync import primary_operator_columns, primary_operator_name

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL_JSON = os.path.join(BASE_DIR, "p_id", "msku_id_full.json")
CLEAN_JSON = os.path.join(BASE_DIR, "p_id", "msku_id_clean_full.json")

logger = logging.getLogger(__name__)


def _vol(row: dict) -> float:
    try:
        return float(row.get("thirty_volume") or 0)
    except (TypeError, ValueError):
        return 0.0


def load_listing_base_rows() -> dict[str, dict]:
    """返回 asin -> 基础行（在售优先 → 近30天销量大者）"""
    path = FULL_JSON if os.path.exists(FULL_JSON) else CLEAN_JSON
    if not os.path.exists(path):
        raise RuntimeError(f"缺少 listing 数据文件: {FULL_JSON} / {CLEAN_JSON}")
    logger.info(f"读取 listing: {path}")
    with open(path, "r", encoding="utf-8") as f:
        items = json.load(f)

    rows: dict[str, list] = {}
    for item in items:
        asin = (item.get("asin") or "").strip()
        if asin:
            rows.setdefault(asin, []).append(item)

    base: dict[str, dict] = {}
    for asin, group in rows.items():
        active = [r for r in group if str(r.get("status")) == "1"]
        base[asin] = max(active or group, key=_vol)
    return base


def operator_needs_update(
    operator: str | None,
    primary_operator: str | None,
    expected: str,
) -> bool:
    """任一同口径字段与源数据不一致时都需要回填。"""
    return (operator or "") != expected or (primary_operator or "") != expected


async def run(apply: bool = False) -> dict:
    base = load_listing_base_rows()
    planned: dict[str, str] = {}
    for asin, row in base.items():
        name = primary_operator_name(row.get("principal_realname"))
        if name:
            planned[asin] = name

    session = async_session_factory()
    updated = 0
    fallback_updated = 0
    try:
        async with session:
            asins = list(planned.keys())
            exist = {}
            for i in range(0, len(asins), 1000):
                chunk = asins[i:i + 1000]
                rows = (await session.execute(
                    select(
                        Product.asin,
                        Product.operator,
                        Product.primary_operator,
                    ).where(Product.asin.in_(chunk))
                )).all()
                for asin, op, primary_op in rows:
                    exist[asin] = (op, primary_op)

            changed = [
                (a, exist[a][0], exist[a][1], n)
                for a, n in planned.items()
                if a in exist and operator_needs_update(*exist[a], n)
            ]
            logger.info(f"listing ASIN {len(base)}，有主负责人 {len(planned)}，"
                        f"库中存在 {len(exist)}，需更新 {len(changed)}")
            for row in changed[:10]:
                logger.info("  %s: operator=%s, primary_operator=%s → %s", *row)

            blank_primary = or_(
                Product.primary_operator.is_(None),
                func.btrim(Product.primary_operator) == "",
            )
            has_operator = Product.operator.isnot(None) & (func.btrim(Product.operator) != "")
            fallback_filter = blank_primary & has_operator
            fallback_count = (
                await session.execute(
                    select(func.count()).select_from(Product).where(fallback_filter)
                )
            ).scalar_one()
            logger.info(f"可用 operator 补齐 primary_operator 的兜底记录 {fallback_count}")

            if apply:
                for asin, _old_operator, _old_primary, new in changed:
                    await session.execute(
                        update(Product).where(Product.asin == asin).values(
                            **primary_operator_columns(new)
                        )
                    )
                    updated += 1
                result = await session.execute(
                    update(Product).where(fallback_filter).values(
                        primary_operator=Product.operator
                    )
                )
                fallback_updated = result.rowcount or 0
                await session.commit()
                logger.info(
                    "已写库：按源数据更新 %s 个，按已有 operator 补齐 %s 个产品",
                    updated,
                    fallback_updated,
                )
            else:
                logger.info("[dry-run] 未写库")
    finally:
        await session.close()
    return {
        "listing": len(base),
        "planned": len(planned),
        "changed": len(changed),
        "updated": updated,
        "fallback": fallback_count,
        "fallback_updated": fallback_updated,
    }


def main_cli() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="回填产品负责人（listing 主负责人）")
    parser.add_argument("--apply", action="store_true", help="实际写库（默认仅统计）")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写库（默认行为）")
    args = parser.parse_args()
    asyncio.run(run(apply=args.apply and not args.dry_run))


if __name__ == "__main__":
    main_cli()
