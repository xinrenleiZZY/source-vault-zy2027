# -*- coding: utf-8 -*-
"""产品成本表：ASIN 维度覆盖字段（展示/维护/Excel导入）

GET  /api/v1/products/{asin}/cost        成本表 + 当前覆盖字段
PUT  /api/v1/products/{asin}/cost        维护覆盖字段（部分更新）
POST /api/v1/products/cost/import        上传 xlsx 模板导入（按 ASIN 匹配填充）
"""

import asyncio
import io
import json
import math
import os
import re
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory, get_session
from app.models.product import Product
from app.models.product_cost import ProductCost
from app.models.task_job import TaskJob
from app.security import current_login_name

router = APIRouter()

COST_IMPORT_FIELD_KEYS = {
    "price": ("售价", "PRICE", "price"),
    "cost_cny": ("采购总成本", "大货单价", "采购成本"),
    "exchange_rate": ("汇率",),
    "length_cm": ("包装长", "长cm", "长度cm"),
    "width_cm": ("包装宽", "宽cm", "宽度cm"),
    "height_cm": ("包装高", "高cm", "高度cm"),
    "weight_kg": ("毛重", "重量kg", "毛重kg", "重量(kg)"),
    "freight_sea_cny": ("海运运费", "海运", "海运单价", "海运单价(¥/kg)"),
    "freight_air_cny": ("空派运费", "空派", "空派单价", "空派单价(¥/kg)"),
    "freight_express_cny": ("快递运费", "快递", "快递单价", "快递单价(¥/kg)"),
    "sorting_fee": ("分拣费", "FBA费"),
    "referral_fee": ("佣金",),
    "packing_fee": ("P卡",),
    "inbound_fee": ("入库配置费",),
    "storage_fee": ("仓储费",),
    "ad_fee": ("广告费",),
    "return_loss": ("退货成本",),
    "over_threshold_loss": ("超阈值",),
    "misc_fee": ("附加费",),
}

COST_TEMPLATE_LABELS = [
    ("asin", "ASIN"),
    ("price", "售价($)"),
    ("cost_cny", "采购总成本(¥)"),
    ("exchange_rate", "汇率"),
    ("length_cm", "包装长(cm)"),
    ("width_cm", "包装宽(cm)"),
    ("height_cm", "包装高(cm)"),
    ("weight_kg", "毛重(kg)"),
    ("freight_sea_cny", "海运单价(¥/kg)"),
    ("freight_air_cny", "空派单价(¥/kg)"),
    ("freight_express_cny", "快递单价(¥/kg)"),
    ("sorting_fee", "分拣费/FBA费($)"),
    ("referral_fee", "佣金($)"),
    ("packing_fee", "P卡费($)"),
    ("inbound_fee", "入库配置费($)"),
    ("storage_fee", "仓储费($)"),
    ("ad_fee", "广告费预算($)"),
    ("return_loss", "退货成本亏损($)"),
    ("over_threshold_loss", "超阈值亏损($)"),
    ("misc_fee", "附加费($)"),
    ("notes", "备注"),
]

COST_FULL_EXPORT_LABELS = [
    ("asin", "ASIN"),
    ("product_name", "产品名称"),
    ("msku", "MSKU"),
    ("primary_operator", "负责人"),
    ("operator", "全部负责人"),
    ("product_level", "产品等级"),
    ("life_cycle", "生命周期"),
    ("product_type", "产品类型"),
    ("category", "分类"),
    ("shop", "店铺"),
    ("status", "状态"),
    ("price", "售价($)"),
    ("cost_cny", "采购总成本(¥)"),
    ("unit_cost_usd", "采购成本($)"),
    ("exchange_rate", "汇率"),
    ("length_cm", "包装长(cm)"),
    ("width_cm", "包装宽(cm)"),
    ("height_cm", "包装高(cm)"),
    ("lingxing_gross_weight_kg", "领星单件毛重(kg)"),
    ("cost_table_weight_kg", "物流成本表毛重(kg)"),
    ("lingxing_box_weight_kg", "领星箱重折算(kg)"),
    ("volume_weight_kg", "体积重(kg)"),
    ("actual_weight_kg", "显示毛重(kg)"),
    ("display_weight_source", "显示毛重来源"),
    ("weight_kg", "计费重量(kg)"),
    ("chargeable_weight_source", "计费重量来源"),
    ("freight_basis", "计费口径"),
    ("is_peak", "旺季运费"),
    ("freight_sea_cny", "海运单价(¥/kg)"),
    ("freight_air_cny", "空派单价(¥/kg)"),
    ("freight_express_cny", "快递单价(¥/kg)"),
    ("sorting_fee", "分拣费/FBA费($)"),
    ("referral_fee", "佣金($)"),
    ("packing_fee", "P卡费($)"),
    ("inbound_fee", "入库配置费($)"),
    ("storage_fee", "仓储费($)"),
    ("storage_volume_cf", "仓储体积(ft³)"),
    ("storage_rate_usd_per_cf", "仓储费率($/ft³/月)"),
    ("storage_fee_basis", "仓储费计算口径"),
    ("is_storage_peak", "仓储旺季"),
    ("ad_fee", "广告费预算($)"),
    ("return_loss", "退货成本亏损($)"),
    ("over_threshold_loss", "超阈值亏损($)"),
    ("misc_fee", "附加费($)"),
    ("sea_freight_usd", "海运运费($)"),
    ("sea_mc", "海运MC($)"),
    ("sea_profit", "海运单件利润($)"),
    ("sea_margin", "海运毛利率"),
    ("sea_profitable", "海运是否盈利"),
    ("air_freight_usd", "空派运费($)"),
    ("air_mc", "空派MC($)"),
    ("air_profit", "空派单件利润($)"),
    ("air_margin", "空派毛利率"),
    ("air_profitable", "空派是否盈利"),
    ("express_freight_usd", "快递运费($)"),
    ("express_mc", "快递MC($)"),
    ("express_profit", "快递单件利润($)"),
    ("express_margin", "快递毛利率"),
    ("express_profitable", "快递是否盈利"),
    ("profitable_modes", "盈利渠道"),
    ("all_profitable", "存在盈利渠道"),
    ("overridden", "覆盖字段"),
    ("notes", "备注"),
]

COST_TEMPLATE_FIELDS = [key for key, _ in COST_TEMPLATE_LABELS]
COST_FULL_EXPORT_FIELDS = [key for key, _ in COST_FULL_EXPORT_LABELS]
COST_TEMPLATE_HEADER_MAP = dict(COST_TEMPLATE_LABELS)
COST_FULL_EXPORT_HEADER_MAP = dict(COST_FULL_EXPORT_LABELS)

_cost_import_queue: asyncio.Queue[str] = asyncio.Queue()
_cost_import_worker: asyncio.Task | None = None


class CostUpdate(BaseModel):
    """成本表覆盖字段（可空=清除该字段）"""
    price: Optional[float] = None
    cost_cny: Optional[float] = None
    exchange_rate: Optional[float] = None
    length_cm: Optional[float] = None
    width_cm: Optional[float] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    freight_sea_cny: Optional[float] = None
    freight_air_cny: Optional[float] = None
    freight_express_cny: Optional[float] = None
    sorting_fee: Optional[float] = None
    referral_fee: Optional[float] = None
    packing_fee: Optional[float] = None
    inbound_fee: Optional[float] = None
    storage_fee: Optional[float] = None
    ad_fee: Optional[float] = None
    return_loss: Optional[float] = None
    over_threshold_loss: Optional[float] = None
    misc_fee: Optional[float] = None
    notes: Optional[str] = None

    model_config = {"extra": "ignore"}


def _override_dict(row: ProductCost | None) -> dict:
    if row is None:
        return {}
    return {
        k: getattr(row, k)
        for k in (
            "price", "cost_cny", "exchange_rate", "length_cm", "width_cm", "height_cm",
            "weight_kg", "freight_sea_cny", "freight_air_cny", "freight_express_cny",
            "sorting_fee", "referral_fee", "packing_fee", "inbound_fee", "storage_fee",
            "ad_fee", "return_loss", "over_threshold_loss", "misc_fee", "notes",
        )
        if getattr(row, k) is not None
    }


async def _load_override(session: AsyncSession, asin: str) -> ProductCost | None:
    return (await session.execute(
        select(ProductCost).where(ProductCost.asin == asin)
    )).scalar_one_or_none()


async def _load_override_map(session: AsyncSession, asins: list[str]) -> dict[str, dict]:
    if not asins:
        return {}
    rows = (await session.execute(
        select(ProductCost).where(ProductCost.asin.in_(asins))
    )).scalars().all()
    return {row.asin: _override_dict(row) for row in rows}


def _cost_management_item(product: Product, override: dict, table: dict) -> dict:
    channels = table.get("channels") or {}
    dims = table.get("dims_cm") or [0, 0, 0]
    return {
        "asin": product.asin,
        "product_name": product.product_name,
        "msku": product.msku,
        "primary_operator": product.primary_operator,
        "operator": product.operator,
        "product_level": product.product_level,
        "life_cycle": product.life_cycle,
        "product_type": product.product_type,
        "category": product.category,
        "shop": product.shop,
        "status": product.status,
        "status_text": product.status_text,
        "price": table.get("price"),
        "cost_cny": table.get("cost_price_cny"),
        "unit_cost_usd": table.get("unit_cost"),
        "exchange_rate": table.get("exchange_rate"),
        "length_cm": dims[0] if len(dims) > 0 else None,
        "width_cm": dims[1] if len(dims) > 1 else None,
        "height_cm": dims[2] if len(dims) > 2 else None,
        "lingxing_gross_weight_kg": getattr(product, "lingxing_gross_weight_kg", None),
        "cost_table_weight_kg": getattr(product, "cost_table_weight_kg", None),
        "lingxing_box_weight_kg": getattr(product, "lingxing_box_weight_kg", None),
        "actual_weight_kg": table.get("actual_weight_kg"),
        "volume_weight_kg": table.get("volume_weight_kg"),
        "display_weight_source": table.get("display_weight_label"),
        "weight_kg": table.get("weight_kg") if table.get("data_complete") else None,
        "chargeable_weight_source": table.get("chargeable_weight_label"),
        "freight_basis": table.get("freight_basis"),
        "is_peak": table.get("is_peak"),
        "is_storage_peak": table.get("is_storage_peak"),
        "sorting_fee": table.get("fba_fee"),
        "referral_fee": table.get("referral_fee"),
        "packing_fee": (channels.get("sea") or {}).get("packing_card"),
        "inbound_fee": (channels.get("sea") or {}).get("inbound_fee"),
        "storage_fee": (channels.get("sea") or {}).get("storage_fee"),
        "storage_volume_cf": table.get("storage_volume_cf"),
        "storage_rate_usd_per_cf": table.get("storage_rate_usd_per_cf"),
        "storage_fee_basis": table.get("storage_fee_basis"),
        "ad_fee": (channels.get("sea") or {}).get("ad_fee"),
        "return_loss": (channels.get("sea") or {}).get("return_loss"),
        "over_threshold_loss": (channels.get("sea") or {}).get("over_threshold_loss"),
        "misc_fee": (channels.get("sea") or {}).get("misc_fee"),
        "freight_sea_cny": (channels.get("sea") or {}).get("freight_fee"),
        "freight_air_cny": (channels.get("air") or {}).get("freight_fee"),
        "freight_express_cny": (channels.get("express") or {}).get("freight_fee"),
        "sea_freight_usd": (channels.get("sea") or {}).get("freight_fee_usd"),
        "sea_mc": (channels.get("sea") or {}).get("mc"),
        "sea_profit": (channels.get("sea") or {}).get("profit"),
        "sea_margin": (channels.get("sea") or {}).get("margin"),
        "sea_profitable": (channels.get("sea") or {}).get("profitable"),
        "air_freight_usd": (channels.get("air") or {}).get("freight_fee_usd"),
        "air_mc": (channels.get("air") or {}).get("mc"),
        "air_profit": (channels.get("air") or {}).get("profit"),
        "air_margin": (channels.get("air") or {}).get("margin"),
        "air_profitable": (channels.get("air") or {}).get("profitable"),
        "express_freight_usd": (channels.get("express") or {}).get("freight_fee_usd"),
        "express_mc": (channels.get("express") or {}).get("mc"),
        "express_profit": (channels.get("express") or {}).get("profit"),
        "express_margin": (channels.get("express") or {}).get("margin"),
        "express_profitable": (channels.get("express") or {}).get("profitable"),
        "profitable_modes": ",".join(
            (channels.get(mode) or {}).get("label") or mode
            for mode in (table.get("profitable_modes") or [])
        ),
        "all_profitable": bool(table.get("all_profitable")),
        "overridden": ",".join(table.get("overridden") or []),
        "notes": override.get("notes"),
        "table": table,
        "overrides": override,
    }


COST_FILTER_FIELDS = set(COST_FULL_EXPORT_FIELDS) | {"status_text"}
EMPTY_COST_FILTER_VALUE = "__empty__"


def _cost_filter_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip().lower()


def _cost_filter_number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _filter_cost_items(items: list[dict], filters: list[dict]) -> list[dict]:
    """按成本列表实际展示字段做服务端后置筛选（含计算派生字段）。"""
    filtered = items
    for condition in filters:
        field = condition.get("field")
        if field not in COST_FILTER_FIELDS:
            continue
        op = condition.get("op")

        def match(item: dict) -> bool:
            raw = item.get(field)
            if op in ("eq", "in"):
                values = condition.get("values") if op == "in" else [condition.get("value")]
                wants = [str(value or "").strip() for value in (values or [])]
                if not wants:
                    return True
                is_empty = raw is None or str(raw).strip() == ""
                if EMPTY_COST_FILTER_VALUE in wants:
                    return is_empty
                if is_empty:
                    return False
                actual = _cost_filter_text(raw)
                return any(actual == _cost_filter_text(value) for value in wants)

            if op == "like":
                needle = str(condition.get("value") or "").strip().lower()
                return not needle or needle in _cost_filter_text(raw)

            if op == "range":
                if raw is None or str(raw).strip() == "":
                    return False
                min_raw = condition.get("min")
                max_raw = condition.get("max")
                if str(min_raw or "").strip() == "" and str(max_raw or "").strip() == "":
                    return True
                actual_number = _cost_filter_number(raw)
                min_number = _cost_filter_number(min_raw)
                max_number = _cost_filter_number(max_raw)
                if actual_number is not None and (
                    (str(min_raw or "").strip() == "" or min_number is not None)
                    and (str(max_raw or "").strip() == "" or max_number is not None)
                ):
                    if min_number is not None and actual_number < min_number:
                        return False
                    if max_number is not None and actual_number > max_number:
                        return False
                    return True
                actual_text = str(raw)
                if str(min_raw or "").strip() and actual_text < str(min_raw):
                    return False
                if str(max_raw or "").strip() and actual_text > str(max_raw):
                    return False
                return True

            return True

        filtered = [item for item in filtered if match(item)]
    return filtered


async def _query_cost_products(
    session: AsyncSession,
    *,
    keyword: str | None = None,
    asins: list[str] | None = None,
    status: bool | None = None,
    life_cycle: str | None = None,
    product_level: str | None = None,
    category: str | None = None,
    product_type: str | None = None,
    operator: str | None = None,
    skip: int | None = None,
    limit: int | None = None,
) -> tuple[int, list[Product]]:
    from app.api.v1.products import _apply_product_filters

    effective_life_cycle = None if life_cycle == "未知" else life_cycle
    query = _apply_product_filters(
        select(Product),
        keyword,
        status,
        effective_life_cycle,
        product_level,
        category,
        product_type,
        operator,
        None,
        asins,
    )
    if life_cycle == "未知":
        query = query.where(or_(
            Product.life_cycle.is_(None),
            Product.life_cycle == "",
            Product.life_cycle == "未知",
        ))
    total = (await session.execute(
        select(func.count()).select_from(query.subquery())
    )).scalar() or 0
    query = query.order_by(Product.asin)
    if skip is not None:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    rows = (await session.execute(query)).scalars().all()
    return int(total), list(rows)


async def _build_cost_management_items(session: AsyncSession, rows: list[Product]) -> list[dict]:
    if not rows:
        return []
    from app.services import new_product_policy
    from app.tasks.calculation_tasks import _get_new_product_cfg

    cfg = await _get_new_product_cfg(session)
    override_map = await _load_override_map(session, [p.asin for p in rows])
    items = []
    for product in rows:
        override = override_map.get(product.asin) or {}
        table = new_product_policy.calc_cost_table(product, cfg=cfg, override=override)
        items.append(_cost_management_item(product, override, table))
    return items


async def build_cost_export_items(
    session: AsyncSession,
    *,
    keyword: str | None = None,
    asins: list[str] | str | None = None,
    status: bool | None = None,
    life_cycle: str | None = None,
    product_level: str | None = None,
    category: str | None = None,
    product_type: str | None = None,
    operator: str | None = None,
    filters: str | None = None,
) -> list[dict]:
    """成本表数据导出（当前筛选结果，全量不分页）。"""
    from app.api.v1.products import _parse_filters
    from app.services.asin_text import parse_asins

    _total, rows = await _query_cost_products(
        session,
        keyword=keyword,
        asins=parse_asins(asins),
        status=status,
        life_cycle=life_cycle,
        product_level=product_level,
        category=category,
        product_type=product_type,
        operator=operator,
    )
    items = await _build_cost_management_items(session, rows)
    return _filter_cost_items(items, _parse_filters(filters))


@router.get("/cost/list")
async def list_cost_management(
    skip: int = 0,
    limit: int = 50,
    keyword: str | None = None,
    asins: list[str] | None = None,
    status: bool | None = None,
    life_cycle: str | None = None,
    product_level: str | None = None,
    category: str | None = None,
    product_type: str | None = None,
    operator: str | None = None,
    filters: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    """产品成本管理列表：产品档案筛选 + 字段筛选 + 三渠道成本表实时计算。"""
    from app.api.v1.products import _parse_filters
    from app.services.asin_text import parse_asins

    parsed_filters = _parse_filters(filters)
    safe_skip = max(0, skip)
    safe_limit = max(1, min(limit, 500))
    query_args = {
        "keyword": keyword,
        "asins": parse_asins(asins),
        "status": status,
        "life_cycle": life_cycle,
        "product_level": product_level,
        "category": category,
        "product_type": product_type,
        "operator": operator,
    }
    if parsed_filters:
        _total, rows = await _query_cost_products(session, **query_args)
        filtered = _filter_cost_items(
            await _build_cost_management_items(session, rows),
            parsed_filters,
        )
        return {
            "total": len(filtered),
            "items": filtered[safe_skip:safe_skip + safe_limit],
        }

    total, rows = await _query_cost_products(
        session,
        **query_args,
        skip=safe_skip,
        limit=safe_limit,
    )
    return {"total": total, "items": await _build_cost_management_items(session, rows)}


async def _cost_table(asin: str, session: AsyncSession, price_override: float | None = None) -> dict:
    from app.services import new_product_policy
    from app.tasks.calculation_tasks import _get_new_product_cfg

    product = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    row = await _load_override(session, asin)
    ov = _override_dict(row)
    cfg = await _get_new_product_cfg(session)
    table = new_product_policy.calc_cost_table(
        product, cfg=cfg, price_override=price_override, override=ov
    )
    return {
        "asin": asin,
        "overrides": ov,
        "table": table,
    }


@router.get("/{asin}/cost")
async def get_product_cost(asin: str, session: AsyncSession = Depends(get_session)):
    return await _cost_table(asin, session)


@router.put("/{asin}/cost")
async def update_product_cost(asin: str, data: CostUpdate, session: AsyncSession = Depends(get_session)):
    product = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    row = await _load_override(session, asin)
    if row is None:
        row = ProductCost(asin=asin)
        session.add(row)
    payload = data.model_dump(exclude_unset=True)
    for k, v in payload.items():
        setattr(row, k, v)
    await session.commit()
    return {"asin": asin, "message": "成本表已保存", "overrides": _override_dict(row)}


def _cell(row: dict, *keys: str) -> float | None:
    """按表头模糊匹配单元格"""
    for k in keys:
        for h, v in row.items():
            if k in str(h):
                if v is None or str(v).strip() == "" or str(v).strip().lower() in ("nan", "none"):
                    return None
                try:
                    value = float(str(v).replace(",", "").strip())
                    return value if math.isfinite(value) else None
                except (TypeError, ValueError):
                    return None
    return None


def _text_cell(row: dict, *keys: str) -> str | None:
    for key in keys:
        for header, value in row.items():
            if key in str(header):
                if value is None or str(value).strip().lower() in ("", "nan", "none"):
                    return None
                return str(value).strip()
    return None


def _extract_asin(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    m = re.search(r"B0[A-Z0-9]{8}", s)
    return m.group(0) if m else (s if re.fullmatch(r"B0[A-Z0-9]{8}", s) else None)


def _read_cost_excel(source: bytes | str):
    import pandas as pd

    payload = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
    df = pd.read_excel(payload)
    if df.empty:
        raise ValueError("Excel 为空")
    headers = [str(h) for h in df.columns]
    if not any(("asin" in h.lower() or "链接" in h) for h in headers):
        raise ValueError("缺少 ASIN 列（ASIN 或 链接/ASIN）")
    return df


def _extract_cost_updates(df) -> tuple[list[dict], int]:
    """把 Excel 行解析为待写字段；同一 ASIN 多行时以最后一行为准。"""
    headers = [str(h) for h in df.columns]
    by_asin: dict[str, dict] = {}
    skipped = 0
    for raw in df.to_dict(orient="records"):
        row = {str(h): v for h, v in raw.items()}
        asin = None
        for header, value in row.items():
            if "asin" in header.lower() or "链接" in header:
                asin = _extract_asin(value)
                if asin:
                    break
        if not asin:
            skipped += 1
            continue
        fields = {
            key: _cell(row, *aliases)
            for key, aliases in COST_IMPORT_FIELD_KEYS.items()
        }
        notes = _text_cell(row, "备注")
        if notes is not None:
            fields["notes"] = notes
        if not any(value is not None for value in fields.values()):
            skipped += 1
            continue
        by_asin[asin] = {"asin": asin, "fields": fields}
    return list(by_asin.values()), skipped


async def _stage_cost_updates(session: AsyncSession, updates: list[dict]) -> dict:
    """在同一事务内更新并按 ASIN 回读核验；调用方核验成功后再提交。"""
    asins = [u["asin"] for u in updates]
    if not asins:
        return {
            "total": 0, "matched": 0, "updated": 0, "verified": 0,
            "skipped": 0, "errors": [],
        }
    product_rows = (await session.execute(
        select(Product.asin).where(Product.asin.in_(asins))
    )).all()
    existing_asins = {r[0] for r in product_rows}
    usable = [u for u in updates if u["asin"] in existing_asins]
    unavailable = len(updates) - len(usable)
    if not usable:
        return {
            "total": len(updates), "matched": 0, "updated": 0, "verified": 0,
            "skipped": unavailable, "errors": [],
        }

    usable_asins = [u["asin"] for u in usable]
    cost_rows = (await session.execute(
        select(ProductCost).where(ProductCost.asin.in_(usable_asins))
    )).scalars().all()
    row_map = {r.asin: r for r in cost_rows}
    expected: dict[str, dict] = {}
    for item in usable:
        asin = item["asin"]
        row = row_map.get(asin)
        if row is None:
            row = ProductCost(asin=asin)
            session.add(row)
            row_map[asin] = row
        clean_fields = {
            key: value for key, value in item["fields"].items()
            if value is not None and key in (set(COST_IMPORT_FIELD_KEYS) | {"notes"})
        }
        for key, value in clean_fields.items():
            setattr(row, key, value)
        expected[asin] = clean_fields

    await session.flush()
    verify_rows = (await session.execute(
        select(ProductCost).where(ProductCost.asin.in_(list(expected)))
    )).scalars().all()
    verify_map = {r.asin: r for r in verify_rows}
    errors: list[str] = []
    for asin, fields in expected.items():
        actual = verify_map.get(asin)
        if actual is None:
            errors.append(f"{asin} 写入后未找到成本表记录")
            continue
        for key, value in fields.items():
            got = getattr(actual, key)
            if isinstance(value, str):
                ok = got == value
            else:
                try:
                    ok = got is not None and math.isclose(float(got), float(value), abs_tol=1e-7)
                except (TypeError, ValueError):
                    ok = False
            if not ok:
                errors.append(f"{asin} {key} 核验失败：期望 {value!r}，实际 {got!r}")
    if errors:
        raise ValueError("；".join(errors[:10]))
    return {
        "total": len(updates),
        "matched": len(usable),
        "updated": len(usable),
        "verified": len(expected),
        "skipped": unavailable,
        "errors": [],
    }


def _cost_import_dir() -> str:
    from app.config import settings

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    export_root = (getattr(settings, "EXPORT_DIR", "") or "").strip() or os.path.join(root, "exports")
    path = os.path.join(export_root, "cost_imports")
    os.makedirs(path, exist_ok=True)
    return path


async def _update_import_job(job_id: str, **values) -> None:
    async with async_session_factory() as session:
        row = (await session.execute(
            select(TaskJob).where(TaskJob.job_id == job_id)
        )).scalar_one_or_none()
        if row is None:
            return
        for key, value in values.items():
            setattr(row, key, value)
        await session.commit()
    status = str(values.get("status") or "")
    if status in ("done", "failed", "cancelled", "interrupted"):
        from app.services.audit_service import update_operation_for_job

        await update_operation_for_job(
            job_id, status,
            str(values.get("error_message")) if values.get("error_message") else None,
        )


async def _run_cost_import_job(job_id: str) -> None:
    file_path = None
    try:
        async with async_session_factory() as session:
            row = (await session.execute(
                select(TaskJob).where(TaskJob.job_id == job_id)
            )).scalar_one_or_none()
        if row is None or row.status == "cancelled":
            return
        params = json.loads(row.params_json or "{}")
        file_path = params.get("file_path")
        if not file_path or not os.path.exists(file_path):
            raise ValueError("导入文件不存在，无法执行")
        await _update_import_job(
            job_id,
            status="running",
            started_at=datetime.now(),
            progress_json=json.dumps({"percent": 10, "stage": "读取 Excel"}, ensure_ascii=False),
        )
        df = await asyncio.to_thread(_read_cost_excel, file_path)
        updates, parse_skipped = _extract_cost_updates(df)
        await _update_import_job(
            job_id,
            progress_json=json.dumps({"percent": 35, "stage": "校验 ASIN 与字段"}, ensure_ascii=False),
        )
        async with async_session_factory() as session:
            stats = await _stage_cost_updates(session, updates)
            stats["skipped"] += parse_skipped
            if stats["updated"] <= 0:
                raise ValueError("没有可更新的有效成本表数据")
            await _update_import_job(
                job_id,
                progress_json=json.dumps({"percent": 80, "stage": "数据库回读核验"}, ensure_ascii=False),
            )
            await session.commit()
        result = {
            **stats,
            "file_name": params.get("file_name"),
            "message": f"导入成功：匹配 {stats['matched']}，更新并核验 {stats['verified']}，跳过 {stats['skipped']}",
        }
        await _update_import_job(
            job_id,
            status="done",
            progress_json=json.dumps({"percent": 100, "stage": "导入成功"}, ensure_ascii=False),
            result_json=json.dumps(result, ensure_ascii=False),
            error_message=None,
            completed_at=datetime.now(),
        )
    except Exception as exc:  # noqa: BLE001
        await _update_import_job(
            job_id,
            status="failed",
            progress_json=json.dumps({"percent": 0, "stage": "导入失败"}, ensure_ascii=False),
            result_json=json.dumps({"message": str(exc)}, ensure_ascii=False),
            error_message=str(exc)[:2000],
            completed_at=datetime.now(),
        )
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass


async def _cost_import_loop() -> None:
    while True:
        job_id = await _cost_import_queue.get()
        try:
            await _run_cost_import_job(job_id)
        finally:
            _cost_import_queue.task_done()


def _ensure_cost_import_worker() -> None:
    global _cost_import_worker
    if _cost_import_worker is None or _cost_import_worker.done():
        _cost_import_worker = asyncio.create_task(_cost_import_loop())


async def resume_cost_import_jobs() -> int:
    """启动时恢复待执行的成本表导入，保持提交时间顺序。"""
    async with async_session_factory() as session:
        rows = (await session.execute(
            select(TaskJob)
            .where(TaskJob.kind == "cost-import", TaskJob.status == "pending")
            .order_by(TaskJob.created_at.asc(), TaskJob.id.asc())
        )).scalars().all()
    if rows:
        _ensure_cost_import_worker()
        for row in rows:
            await _cost_import_queue.put(row.job_id)
    return len(rows)


@router.post("/cost/import-task")
async def enqueue_cost_table_import(
    request: Request,
    file: UploadFile = File(...),
    operator: str | None = None,
):
    """上传成本表并登记后台导入任务；核验成功后才进入 done 终态。"""
    filename = file.filename or ""
    if not filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="仅支持 xlsx/xls 文件")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    # 上传即做结构预检，避免无效文件进入队列后才失败。
    try:
        _read_cost_excel(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    task_id = uuid.uuid4().hex[:12]
    ext = ".xls" if filename.lower().endswith(".xls") else ".xlsx"
    stored_name = f"{task_id}{ext}"
    file_path = os.path.join(_cost_import_dir(), stored_name)
    with open(file_path, "wb") as handle:
        handle.write(content)

    params = {
        "file_name": os.path.basename(filename),
        "file_path": file_path,
        "file_size": len(content),
    }
    async with async_session_factory() as session:
        session.add(TaskJob(
            job_id=task_id,
            kind="cost-import",
            status="pending",
            operator=(operator or "").strip() or None,
            created_by=current_login_name(request),
            params_json=json.dumps(params, ensure_ascii=False),
            progress_json=json.dumps({"percent": 0, "stage": "等待中"}, ensure_ascii=False),
        ))
        await session.commit()
    _ensure_cost_import_worker()
    await _cost_import_queue.put(task_id)
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, task_id)
    return {
        "message": "成本表导入任务已提交，可在任务大厅查看进度",
        "task_id": task_id,
        "status": "pending",
        "file_name": params["file_name"],
    }


@router.post("/cost/import")
async def import_cost_table(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    """同步导入成本表 Excel（兼容旧入口）；页面新入口使用 import-task。"""
    if not (file.filename or "").lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="仅支持 xlsx/xls 文件")
    try:
        df = _read_cost_excel(await file.read())
        updates, parse_skipped = _extract_cost_updates(df)
        stats = await _stage_cost_updates(session, updates)
        stats["skipped"] += parse_skipped
        if stats["updated"] <= 0:
            raise ValueError("没有可更新的有效成本表数据")
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    await session.commit()
    return {
        "message": f"导入完成：匹配 {stats['matched']}，更新并核验 {stats['verified']}，跳过 {stats['skipped']}",
        **stats,
    }
