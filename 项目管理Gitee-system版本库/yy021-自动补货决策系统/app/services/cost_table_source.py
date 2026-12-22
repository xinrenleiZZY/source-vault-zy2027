"""物流成本表数据源：按 SKU/品名刷新采购成本和包装参数。

数据源为物流实时库的成本表开放接口：
    GET {LOGISTICS_API_URL}/api/v1/costs

每条记录优先读取 ``normalized_fields``，并兼容原始 ``fields``。可同步：
采购成本、包装长宽高、单箱重量与单位、单箱数量。单件毛重按
``单箱重量 / 单箱数量`` 折算为 kg。

匹配优先级：MSKU 精确匹配 > 规范化完整品名匹配。单个字段存在重复冲突时
只跳过该字段，不阻断其余唯一字段。ASIN 维度的 product_costs 人工覆盖仍在
成本计算时拥有最高优先级。
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.product import Product
from app.services.product_spec_sync import normalize_product_name
from app.services.raw_store import collect_raw

COST_TABLE_PATH = "/api/v1/costs"
COST_TABLE_PAGE_SIZE = 500
COST_TABLE_MAX_PAGES = 100
SKU_FIELD_NAMES = ("×SKU", "SKU", "sku", "商品SKU", "产品SKU", "sellerSku")


def parse_purchase_cost(value: Any) -> Decimal | None:
    """解析采购总成本；只接受大于 0 的有效数值。"""
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("¥", "").replace("￥", "")
    if not text:
        return None
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() and number > 0 else None


def parse_positive_number(value: Any) -> Decimal | None:
    """解析大于 0 的数值，兼容飞书字符串和数字类型。"""
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("，", "")
    text = text.replace("cm", "").replace("CM", "").strip()
    if not text:
        return None
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() and number > 0 else None


def _normalized_cost_fields(item: dict) -> dict:
    normalized = item.get("normalized_fields")
    if isinstance(normalized, dict):
        return normalized
    fields = item.get("fields")
    return fields if isinstance(fields, dict) else {}


def _first_field(fields: dict, aliases: tuple[str, ...]) -> Any:
    return next((fields[name] for name in aliases if name in fields), None)


def _extract_sku(fields: dict) -> str:
    for name in SKU_FIELD_NAMES:
        value = fields.get(name)
        if value is not None and str(value).strip():
            return str(value).strip().casefold()
    normalized = {
        str(key).strip().casefold().replace("_", "").replace("-", ""): value
        for key, value in fields.items()
    }
    for alias in ("sku", "商品sku", "产品sku", "sellersku"):
        value = normalized.get(alias)
        if value is not None and str(value).strip():
            return str(value).strip().casefold()
    return ""


def parse_weight_kg(value: Any, unit: Any) -> float | None:
    """把单箱重量换算为 kg；单位缺失时按 kg，未知单位时拒绝猜测。"""
    number = parse_positive_number(value)
    if number is None:
        return None
    unit_text = str(unit or "").strip().casefold().replace(" ", "")
    if not unit_text or unit_text in {"kg", "kgs", "千克", "公斤", "kilogram", "kilograms"}:
        return round(float(number), 6)
    if unit_text in {"g", "克", "gram", "grams"}:
        return round(float(number / Decimal("1000")), 6)
    return None


def parse_box_quantity(value: Any) -> int | None:
    number = parse_positive_number(value)
    if number is None or number != number.to_integral_value():
        return None
    return int(number)


def _cost_attributes(item: dict) -> dict:
    fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
    normalized = _normalized_cost_fields(item)
    dims_values = tuple(
        parse_positive_number(_first_field(normalized, (name,)))
        for name in ("包装规格长", "包装规格宽", "包装规格高")
    )
    dims = (
        tuple(round(float(value), 4) for value in dims_values)
        if all(value is not None for value in dims_values)
        else None
    )
    box_weight = parse_weight_kg(
        _first_field(normalized, ("单箱重量",)),
        _first_field(normalized, ("单箱计重单位", "单箱重量单位")),
    )
    box_quantity = parse_box_quantity(_first_field(normalized, ("单箱数量", "单箱数量(pcs)")))
    actual_weight = (
        round(box_weight / box_quantity, 6)
        if box_weight is not None and box_quantity is not None
        else None
    )
    return {
        "cost": parse_purchase_cost(_first_field(normalized, ("采购成本", "采购总成本"))),
        "dims": dims,
        "weight_kg": actual_weight,
        "box_weight_kg": box_weight,
        "box_quantity": box_quantity,
    }


def _collapse_attribute_candidates(
    candidates: dict[str, list[dict]],
) -> tuple[dict[str, dict], int]:
    """按字段保留唯一值；重名记录中冲突的字段单独跳过。"""
    resolved: dict[str, dict] = {}
    conflict_keys = 0
    for key, rows in candidates.items():
        values: dict[str, set] = {}
        for row in rows:
            for field, value in row.items():
                if value is not None:
                    values.setdefault(field, set()).add(value)
        item = {field: next(iter(found)) for field, found in values.items() if len(found) == 1}
        if any(len(found) > 1 for found in values.values()):
            conflict_keys += 1
        if item:
            resolved[key] = item
    return resolved, conflict_keys


def build_cost_attribute_indexes(items: list[dict]) -> tuple[dict[str, dict], dict[str, dict], dict]:
    """构建 SKU 与规范化品名的成本/包装参数索引。"""
    by_name: dict[str, list[dict]] = {}
    by_sku: dict[str, list[dict]] = {}
    named_records = 0
    sku_records = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
        attrs = _cost_attributes(item)
        if not any(value is not None for value in attrs.values()):
            continue
        name = normalize_product_name(fields.get("品名"))
        if name:
            named_records += 1
            by_name.setdefault(name, []).append(attrs)
        sku = _extract_sku(fields)
        if sku:
            sku_records += 1
            by_sku.setdefault(sku, []).append(attrs)

    name_index, name_conflicts = _collapse_attribute_candidates(by_name)
    sku_index, sku_conflicts = _collapse_attribute_candidates(by_sku)
    return name_index, sku_index, {
        "source_records": len(items),
        "records_with_name": named_records,
        "records_with_sku": sku_records,
        "unique_name_keys": len(name_index),
        "unique_sku_keys": len(sku_index),
        "conflict_names": name_conflicts,
        "conflict_skus": sku_conflicts,
    }


def build_cost_name_index(items: list[dict]) -> tuple[dict[str, Decimal], dict]:
    """按规范化完整品名构建唯一成本映射。

    同名记录成本一致时视为可用；同名记录出现多个成本时视为冲突并跳过，
    由旧采购成本来源兜底。
    """
    candidates: dict[str, set[Decimal]] = {}
    records_with_name = 0
    records_with_cost = 0
    for item in items:
        fields = item.get("fields") if isinstance(item, dict) else None
        if not isinstance(fields, dict):
            continue
        name = normalize_product_name(fields.get("品名"))
        if not name:
            continue
        records_with_name += 1
        cost = parse_purchase_cost(fields.get("采购总成本"))
        if cost is None:
            continue
        records_with_cost += 1
        candidates.setdefault(name, set()).add(cost)

    cost_map: dict[str, Decimal] = {}
    conflicts: list[str] = []
    for name, costs in candidates.items():
        if len(costs) == 1:
            cost_map[name] = next(iter(costs))
        else:
            conflicts.append(name)
    return cost_map, {
        "source_records": len(items),
        "records_with_name": records_with_name,
        "records_with_cost": records_with_cost,
        "unique_cost_names": len(cost_map),
        "conflict_names": len(conflicts),
    }


async def fetch_cost_table_items() -> tuple[list[dict], dict]:
    """分页拉取成本表全部记录，并归档每页原始响应。"""
    base_url = (settings.LOGISTICS_API_URL or "").strip()
    if not base_url:
        raise RuntimeError("未配置 LOGISTICS_API_URL，无法同步采购成本表")

    url = f"{base_url.rstrip('/')}{COST_TABLE_PATH}"
    headers = {"Content-Type": "application/json"}
    if settings.LOGISTICS_API_TOKEN:
        headers["X-API-Token"] = settings.LOGISTICS_API_TOKEN

    all_items: list[dict] = []
    total = 0
    pages = 0
    async with httpx.AsyncClient(timeout=settings.LOGISTICS_API_TIMEOUT) as client:
        for page in range(1, COST_TABLE_MAX_PAGES + 1):
            params = {"page": page, "page_size": COST_TABLE_PAGE_SIZE}
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()
            collect_raw(
                "cost_table_by_product",
                payload,
                url=url,
                method="GET",
                params=params,
                status_code=response.status_code,
            )
            if not isinstance(payload, dict) or payload.get("code") not in (None, 0):
                message = payload.get("message") if isinstance(payload, dict) else None
                raise RuntimeError(f"采购成本表接口返回失败：{message or '响应格式异常'}")
            data = payload.get("data")
            if not isinstance(data, dict):
                raise RuntimeError("采购成本表接口缺少 data 字段")
            items = data.get("items")
            if not isinstance(items, list):
                raise RuntimeError("采购成本表接口缺少 data.items 列表")
            pages = page
            all_items.extend(item for item in items if isinstance(item, dict))
            try:
                total = int(data.get("total") or total)
            except (TypeError, ValueError):
                total = total
            if not items or (total > 0 and len(all_items) >= total):
                break
            if total <= 0 and len(items) < COST_TABLE_PAGE_SIZE:
                break

    return all_items, {
        "total": len(all_items),
        "reported_total": total,
        "pages": pages,
    }


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


async def refresh_product_costs_from_cost_table(session: AsyncSession) -> dict:
    """用物流成本表刷新采购成本、包装规格、单件毛重和单箱数量。"""
    items, fetch_stats = await fetch_cost_table_items()
    name_index, sku_index, index_stats = build_cost_attribute_indexes(items)
    products = (await session.execute(select(Product))).scalars().all()

    matched = 0
    matched_by_sku = 0
    matched_by_name = 0
    updated = 0
    unchanged = 0
    no_match = 0
    blank_name = 0
    cost_updated = 0
    specs_updated = 0
    cost_table_weight_updated = 0
    box_quantity_updated = 0
    for product in products:
        normalized_name = normalize_product_name(product.product_name)
        normalized_sku = str(getattr(product, "msku", "") or "").strip().casefold()
        preferred = sku_index.get(normalized_sku) if normalized_sku else None
        match_source = "sku" if preferred else None
        if preferred is None and normalized_name:
            preferred = name_index.get(normalized_name)
            match_source = "name" if preferred else None
        if not normalized_name and not normalized_sku:
            blank_name += 1
            continue
        if not preferred:
            no_match += 1
            continue
        matched += 1
        if match_source == "sku":
            matched_by_sku += 1
        else:
            matched_by_name += 1

        changed = False

        preferred_cost = preferred.get("cost")
        current_cost = parse_purchase_cost(product.cost_price)
        if preferred_cost is not None and current_cost != preferred_cost:
            product.cost_price = _decimal_text(preferred_cost)
            cost_updated += 1
            changed = True

        dims = preferred.get("dims")
        if dims is not None:
            current_dims = (
                getattr(product, "length_cm", None),
                getattr(product, "width_cm", None),
                getattr(product, "height_cm", None),
            )
            if current_dims != dims:
                product.length_cm, product.width_cm, product.height_cm = dims
                specs_updated += 1
                changed = True

        weight = preferred.get("weight_kg")
        if weight is not None and getattr(product, "cost_table_weight_kg", None) != weight:
            product.cost_table_weight_kg = weight
            cost_table_weight_updated += 1
            changed = True

        box_quantity = preferred.get("box_quantity")
        if box_quantity is not None and getattr(product, "box_quantity", None) != box_quantity:
            product.box_quantity = box_quantity
            box_quantity_updated += 1
            changed = True

        if changed:
            updated += 1
        else:
            unchanged += 1

    await session.commit()
    return {
        **fetch_stats,
        **index_stats,
        "products": len(products),
        "matched": matched,
        "matched_by_sku": matched_by_sku,
        "matched_by_name": matched_by_name,
        "updated": updated,
        "unchanged": unchanged,
        "cost_updated": cost_updated,
        "specs_updated": specs_updated,
        "cost_table_weight_updated": cost_table_weight_updated,
        # 兼容旧统计字段
        "weight_updated": cost_table_weight_updated,
        "box_quantity_updated": box_quantity_updated,
        "fallback_no_match": no_match,
        "blank_product_name": blank_name,
    }
