# -*- coding: utf-8 -*-
"""基础数据刷新（每日计算前执行）

顺序严格按依赖：节日候选/产品类型 → 当前节日周期 → 新老品与 SABCD 等级 → 生命周期。
避免新同步产品带着空基础字段进入计算导致分数失真。
"""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product

logger = logging.getLogger(__name__)


async def refresh_foundation(session: AsyncSession, write: bool = True,
                             asins: list[str] | set[str] | tuple[str, ...] | None = None) -> dict:
    """刷新启用产品的基础字段并提交；传入 asins 时只处理这些产品。"""
    from scripts.assign_product_levels import run_assign_levels
    from scripts.assign_festival_from_tags import run_assign_festival
    from app.services.product_cycle import resolve_product_cycle_context

    selected = sorted({str(a) for a in (asins or []) if a}) or None
    if asins is not None and not selected:
        return {"total": 0, "asins": [], "levels": {}, "festivals": {},
                "lifecycle_updated": 0, "semantic": {}, "category_level2": {}}

    # 1) 节日候选 + 产品类型（listing 标签）
    fest_stats = await run_assign_festival(session, dry_run=not write, asins=selected)
    # 2) 根据当前日期解析单节日/多节日/长期模式，再计算等级与生命周期。
    product_query = select(Product).where(Product.status == True).order_by(Product.asin)  # noqa: E712
    if selected is not None:
        product_query = product_query.where(Product.asin.in_(selected))
    products = (await session.execute(product_query)).scalars().all()
    lifecycle_updated = 0
    cycle_status_counts: dict[str, int] = {}
    for p in products:
        old_life_cycle = p.life_cycle
        context = await resolve_product_cycle_context(session, p, persist=write)
        cycle_status_counts[context.cycle_status] = (
            cycle_status_counts.get(context.cycle_status, 0) + 1
        )
        if context.life_cycle and old_life_cycle != context.life_cycle:
            lifecycle_updated += 1
    level_stats = await run_assign_levels(session, dry_run=not write, asins=selected)
    if write:
        await session.commit()
    # 4) 语义分类（AI 判定装饰品/非装饰品，供缓存天数使用）
    from app.services.semantic_classify import refresh_semantic_classifications

    semantic_stats = await refresh_semantic_classifications(
        session, write=write, asins=selected
    )
    # 5) 纸质印刷类二级分类语义分析（AI 判定是否纸灯笼类 → 写 products.sub_category，影响大货工期）
    from app.services.category_semantic import refresh_category_semantics

    category_level2_stats = await refresh_category_semantics(
        session, write=write, asins=selected
    )
    logger.info("基础数据刷新完成: levels=%s festivals=%s lifecycle_updated=%s semantic=%s category_level2=%s",
                level_stats, fest_stats, lifecycle_updated, semantic_stats, category_level2_stats)
    return {
        "total": len(products),
        "asins": [p.asin for p in products],
        "levels": level_stats,
        "festivals": fest_stats,
        "lifecycle_updated": lifecycle_updated,
        "cycle_status": cycle_status_counts,
        "semantic": semantic_stats,
        "category_level2": category_level2_stats,
    }
