# -*- coding: utf-8 -*-
"""导出中心：各列表页的导出来源适配器（与页面列表接口同口径）

约定（供 export_center._build_dataset 使用）：
  FIELDS：字段标签表 —— 键顺序即导出列顺序，也是「合法字段」白名单
  build_items(session, **params)：按筛选取**全量**数据（不分页，导出不受页面分页限制）
  load(fields)：字段解析（按 FIELDS 顺序、去重、白名单过滤；空→默认字段）
  value(item, key)：单元格格式化（标量字段通用实现）

新增页面导出的做法：在本模块加一个 build_items + 注册到 SOURCES，
再到 export_center.SOURCE_META 登记 label/path/params/file_prefix 即可。
"""

from __future__ import annotations

import logging
from typing import Callable

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category_leadtime import CategoryLeadtime
from app.models.category_semantic import CategorySemanticClassification
from app.models.product import Product
from app.models.semantic_classification import SemanticClassification
from app.services.category_semantic import LANTERN

logger = logging.getLogger(__name__)


def load_keys(fields, labels: dict[str, str]) -> list[str]:
    """导出字段解析：字符串(逗号分隔)/列表 → 合法字段（按 FIELDS 定义顺序、去重）；空→全部"""
    if isinstance(fields, str):
        raw = [f.strip() for f in fields.split(",")]
    elif isinstance(fields, (list, tuple)):
        raw = [str(f).strip() for f in fields]
    else:
        raw = []
    keys = [k for k in raw if k in labels]
    keys = sorted(dict.fromkeys(keys), key=list(labels).index)
    return keys or list(labels)


def cell_value(item: dict, key: str):
    """单元格格式化：None→空串；日期/时间取到日；布尔→是/否；其余原样"""
    v = item.get(key)
    if v is None:
        return ""
    if key.endswith("_at") or key.endswith("_date"):
        return str(v)[:19] if key.endswith("_at") else str(v)[:10]
    if isinstance(v, bool):
        return "是" if v else "否"
    return v


# ────────────────────────── 各来源 ──────────────────────────

SEMANTIC_FIELDS: dict[str, str] = {
    "asin": "ASIN",
    "listing_title": "亚马逊标题",
    "semantic_classification": "语义分类（装饰品/非装饰品）",
    "updated_at": "更新时间",
}


async def build_semantic_items(session: AsyncSession, **_params) -> list[dict]:
    """缓存天数语义分类（全部记录）"""
    rows = (await session.execute(
        select(SemanticClassification).order_by(SemanticClassification.updated_at.desc())
    )).scalars().all()
    return [
        {"asin": r.asin, "listing_title": r.listing_title,
         "semantic_classification": r.semantic_classification,
         "updated_at": r.updated_at.strftime("%Y-%m-%d %H:%M:%S") if r.updated_at else None}
        for r in rows
    ]


CATEGORY_SEMANTIC_FIELDS: dict[str, str] = {
    "asin": "ASIN",
    "product_name": "品名",
    "listing_title": "亚马逊标题",
    "level1_category": "一级分类",
    "product_category": "领星二级分类",
    "semantic_level2": "语义判定",
    "applied_sub_category": "生效二级分类",
    "verdict_source": "判定来源",
    "lead_time_days": "生效工期(天)",
    "updated_at": "更新时间",
}

_SOURCE_LABEL = {"product_name_exclude": "品名排除词", "product_name": "品名规则", "ai": "AI标题语义"}


async def build_category_semantic_items(
    session: AsyncSession, *, only_lantern: bool | None = None, keyword: str | None = None,
    **_params,
) -> list[dict]:
    """纸质印刷类二级分类语义分析（筛选口径与页面一致：只看纸灯笼 / 关键词）"""
    stmt = (
        select(CategorySemanticClassification, Product.product_name,
               Product.category, Product.sub_category)
        .join(Product, Product.asin == CategorySemanticClassification.asin, isouter=True)
    )
    if only_lantern:
        stmt = stmt.where(CategorySemanticClassification.semantic_level2 == LANTERN)
    if keyword:
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(
            CategorySemanticClassification.asin.ilike(kw),
            CategorySemanticClassification.listing_title.ilike(kw),
            Product.product_name.ilike(kw),
        ))
    rows = (await session.execute(
        stmt.order_by(CategorySemanticClassification.updated_at.desc())
    )).all()
    out = []
    for r in rows:
        c, pname, pcat, sub = r[0], r[1], r[2], r[3]
        out.append({
            "asin": c.asin,
            "product_name": pname,
            "listing_title": c.listing_title,
            "level1_category": c.level1_category,
            "product_category": pcat,
            "semantic_level2": c.semantic_level2,
            "applied_sub_category": c.applied_sub_category or sub,
            "verdict_source": _SOURCE_LABEL.get(c.verdict_source or "", c.verdict_source or ""),
            "lead_time_days": c.lead_time_days,
            "updated_at": c.updated_at.strftime("%Y-%m-%d %H:%M:%S") if c.updated_at else None,
        })
    return out


ASIN_LIST_FIELDS: dict[str, str] = {
    "asin": "ASIN",
    "product_name": "品名",
    "category": "分类",
    "operator": "负责人",
    "life_cycle": "生命周期",
    "product_level": "等级",
    "status_text": "状态",
    "in_db": "库中是否存在",
}


async def build_asin_list_items(
    session: AsyncSession, *, tab: str = "available", keyword: str | None = None, **_params,
) -> list[dict]:
    """ASIN 列表（tab：available/all/keep/exclude，与页面同一取数口径，全量不分页）"""
    from app.api.v1.products import build_asin_list_items as _build

    _total, items = await _build(session, tab=tab, keyword=keyword)
    return items


CATEGORY_LEADTIME_FIELDS: dict[str, str] = {
    "level1_category": "一级分类",
    "level2_category": "二级分类",
    "lead_time_min": "工期下限(天)",
    "lead_time_max": "工期上限(天)",
    "lead_time_mid": "工期中间值(天)",
    "notes": "备注",
    "created_at": "创建时间",
}


async def build_category_leadtime_items(session: AsyncSession, **_params) -> list[dict]:
    """分类工期配置表（只读快照）"""
    rows = (await session.execute(
        select(CategoryLeadtime).order_by(CategoryLeadtime.level1_category, CategoryLeadtime.level2_category)
    )).scalars().all()
    out = []
    for r in rows:
        lo, hi = r.lead_time_min, r.lead_time_max
        mid = (lo + hi) // 2 if (lo and hi) else (lo or hi)
        out.append({
            "level1_category": r.level1_category,
            "level2_category": r.level2_category,
            "lead_time_min": lo,
            "lead_time_max": hi,
            "lead_time_mid": mid,
            "notes": r.notes,
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S") if r.created_at else None,
        })
    return out


INVENTORY_HEALTH_FIELDS: dict[str, str] = {
    "asin": "ASIN",
    "product_name": "品名",
    "primary_operator": "主运营负责人",
    "available_stock": "可用库存",
    "inventory_days": "库存天数",
    "urgency_level": "紧急程度",
    "replenishment_cycle": "补货周期",
    "purchase_trigger": "触发",
    "urgency_score": "紧急评分",
    "suggested_qty": "建议数量",
    "purchase_score": "评分",
    "purchase_level": "级别",
    "product_level": "产品等级",
    "life_cycle": "生命周期",
    "product_type": "产品类型",
    "forecast_total": "预测总销量",
    "calc_date": "计算日期",
}


async def build_inventory_health_items(
    session: AsyncSession, *, keyword: str | None = None, operator: str | None = None,
    urgency: str | None = None, purchase_level: str | None = None, **_params,
) -> list[dict]:
    """库存健康分析（与页面同一筛选口径，**不受页面 limit=200 限制**，导出全量）"""
    from app.api.v1.calculation import _inventory_health_items

    _total, items, _thresholds = await _inventory_health_items(
        session, keyword=keyword, operator=operator, urgency=urgency,
        purchase_level=purchase_level, skip=None, limit=None,
    )
    return items


class SourceSpec:
    def __init__(self, fields: dict[str, str], builder: Callable):
        self.fields = fields
        self.builder = builder

    def load(self, fields) -> list[str]:
        return load_keys(fields, self.fields)

    @staticmethod
    def value(item: dict, key: str):
        return cell_value(item, key)


SOURCES: dict[str, SourceSpec] = {
    "semantic_classifications": SourceSpec(SEMANTIC_FIELDS, build_semantic_items),
    "category_semantics": SourceSpec(CATEGORY_SEMANTIC_FIELDS, build_category_semantic_items),
    "asin_list": SourceSpec(ASIN_LIST_FIELDS, build_asin_list_items),
    "category_leadtimes": SourceSpec(CATEGORY_LEADTIME_FIELDS, build_category_leadtime_items),
    "inventory_health": SourceSpec(INVENTORY_HEALTH_FIELDS, build_inventory_health_items),
}
