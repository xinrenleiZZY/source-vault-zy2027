"""纸质印刷类二级分类语义分析 API 路由（随「基础数据刷新」更新，本页仅展示）

AI（DeepSeek）分析亚马逊标题判定是否「纸灯笼类」；判为纸灯笼的产品会写
products.sub_category='纸灯笼'，使其大货工期改用 category_leadtimes 的
（纸质印刷类, 纸灯笼）行。
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.category_semantic import CategorySemanticClassification
from app.models.product import Product
from app.schemas.reference import CategorySemanticPage
from app.services.category_semantic import LANTERN

router = APIRouter()


@router.get("", response_model=CategorySemanticPage)
async def list_category_semantics(
    skip: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=2000),
    only_lantern: bool = Query(False, description="只看判定为纸灯笼的产品"),
    keyword: str | None = Query(None, description="按 ASIN / 标题 / 品名模糊搜索"),
    session: AsyncSession = Depends(get_session),
):
    """二级分类语义分析列表（按更新时间倒序，返回 total + 纸灯笼数量 + items）"""
    base = (
        select(CategorySemanticClassification, Product.product_name,
               Product.category, Product.sub_category)
        .join(Product, Product.asin == CategorySemanticClassification.asin, isouter=True)
    )
    if only_lantern:
        base = base.where(CategorySemanticClassification.semantic_level2 == LANTERN)
    if keyword:
        kw = f"%{keyword.strip()}%"
        base = base.where(or_(
            CategorySemanticClassification.asin.ilike(kw),
            CategorySemanticClassification.listing_title.ilike(kw),
            Product.product_name.ilike(kw),
        ))

    total = (await session.execute(
        select(func.count()).select_from(base.subquery())
    )).scalar() or 0
    lantern_count = (await session.execute(
        select(func.count()).select_from(CategorySemanticClassification)
        .where(CategorySemanticClassification.semantic_level2 == LANTERN)
    )).scalar() or 0

    rows = (await session.execute(
        base.order_by(CategorySemanticClassification.updated_at.desc()).offset(skip).limit(limit)
    )).all()

    items = [
        {
            "asin": r[0].asin,
            "listing_title": r[0].listing_title,
            "product_name": r[1],
            "level1_category": r[0].level1_category,
            "product_category": r[2],
            "sub_category": r[3],
            "semantic_level2": r[0].semantic_level2,
            "applied_sub_category": r[0].applied_sub_category,
            "verdict_source": r[0].verdict_source,
            "lead_time_days": r[0].lead_time_days,
            "updated_at": r[0].updated_at,
        }
        for r in rows
    ]
    return {"total": total, "lantern_count": lantern_count, "items": items}
