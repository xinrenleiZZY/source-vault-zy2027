"""按产品名称从领星 product/lists 补齐包装尺寸和重量。

物流成本表同步完成后，仅对仍缺少尺寸/重量的产品执行本兜底。使用规范化
产品名称匹配领星最新原始数据，只有同名记录给出唯一值时才写入。
"""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product
from app.models.product_lists_raw import ProductListsRaw


def normalize_product_name(value: str | None) -> str:
    """统一大小写、全半角和标点，只保留文字、字母和数字。"""
    text = unicodedata.normalize("NFKC", str(value or "")).lower().strip()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text)


def _number(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def build_name_spec_sources(
    rows,
) -> tuple[
    dict[str, set[tuple[float, float, float]]],
    dict[str, set[float]],
    dict[str, set[float]],
]:
    """按规范化品名汇总尺寸、单件毛重和箱重折算毛重。"""
    dimensions: dict[str, set[tuple[float, float, float]]] = {}
    direct_weights: dict[str, set[float]] = {}
    box_weights: dict[str, set[float]] = {}
    for row in rows:
        name = normalize_product_name(getattr(row, "product_name", None))
        if not name:
            continue
        length = _number(getattr(row, "cg_package_length", None))
        width = _number(getattr(row, "cg_package_width", None))
        height = _number(getattr(row, "cg_package_height", None))
        if length > 0 and width > 0 and height > 0:
            dimensions.setdefault(name, set()).add((
                round(length, 4), round(width, 4), round(height, 4),
            ))

        gross_g = _number(getattr(row, "cg_product_gross_weight", None))
        box_pcs = _number(getattr(row, "cg_box_pcs", None))
        box_weight = _number(getattr(row, "cg_box_weight", None))
        if gross_g > 0:
            direct_weights.setdefault(name, set()).add(round(gross_g / 1000, 6))
        if box_weight > 0 and box_pcs > 0:
            box_weights.setdefault(name, set()).add(round(box_weight / box_pcs, 6))
    return dimensions, direct_weights, box_weights


def build_name_spec_index(rows) -> tuple[dict[str, set[tuple[float, float, float]]], dict[str, set[float]]]:
    """兼容旧调用：合并单件毛重和箱重折算毛重。"""
    dimensions, direct_weights, box_weights = build_name_spec_sources(rows)
    weights: dict[str, set[float]] = {}
    for name in set(direct_weights) | set(box_weights):
        weights[name] = direct_weights.get(name, set()) | box_weights.get(name, set())
    return dimensions, weights


def choose_spec(
    product_name: str | None,
    dimensions: dict[str, set[tuple[float, float, float]]],
    weights: dict[str, set[float]],
) -> tuple[tuple[float, float, float] | None, float | None, bool]:
    """返回唯一尺寸、唯一重量、是否为名称冲突。"""
    name = normalize_product_name(product_name)
    if not name:
        return None, None, False
    dim_candidates = dimensions.get(name) or set()
    weight_candidates = weights.get(name) or set()
    ambiguous = len(dim_candidates) > 1 or len(weight_candidates) > 1
    dims = next(iter(dim_candidates)) if len(dim_candidates) == 1 else None
    weight = next(iter(weight_candidates)) if len(weight_candidates) == 1 else None
    return dims, weight, ambiguous


async def sync_missing_specs_by_product_name(session: AsyncSession) -> dict:
    """同步领星尺寸、单件毛重、箱重折算并更新展示毛重。"""
    raw_rows = (await session.execute(
        select(
            ProductListsRaw.product_name,
            ProductListsRaw.cg_package_length,
            ProductListsRaw.cg_package_width,
            ProductListsRaw.cg_package_height,
            ProductListsRaw.cg_product_gross_weight,
            ProductListsRaw.cg_box_pcs,
            ProductListsRaw.cg_box_weight,
        ).where(ProductListsRaw.status == 1)
    )).all()
    dimensions, direct_weights, box_weights = build_name_spec_sources(raw_rows)

    products = (await session.execute(select(Product))).scalars().all()
    dims_updated = 0
    direct_weight_updated = 0
    box_weight_updated = 0
    display_weight_updated = 0
    matched = 0
    ambiguous = 0
    unresolved = 0
    for product in products:
        name = normalize_product_name(product.product_name)
        dim_candidates = dimensions.get(name) or set()
        direct_candidates = direct_weights.get(name) or set()
        box_candidates = box_weights.get(name) or set()
        is_ambiguous = (
            len(dim_candidates) > 1
            or len(direct_candidates) > 1
            or len(box_candidates) > 1
        )
        if is_ambiguous:
            ambiguous += 1
            continue
        dims = next(iter(dim_candidates)) if len(dim_candidates) == 1 else None
        direct_weight = next(iter(direct_candidates)) if len(direct_candidates) == 1 else None
        box_weight = next(iter(box_candidates)) if len(box_candidates) == 1 else None
        if dims is None and direct_weight is None and box_weight is None:
            unresolved += 1
            continue
        matched += 1
        current_complete = all(_number(getattr(product, key, None)) > 0 for key in (
            "length_cm", "width_cm", "height_cm",
        ))
        if dims is not None and not current_complete:
            product.length_cm, product.width_cm, product.height_cm = dims
            dims_updated += 1
        if direct_weight is not None and _number(product.lingxing_gross_weight_kg) != direct_weight:
            product.lingxing_gross_weight_kg = direct_weight
            direct_weight_updated += 1
        if box_weight is not None and _number(product.lingxing_box_weight_kg) != box_weight:
            product.lingxing_box_weight_kg = box_weight
            box_weight_updated += 1

        volume_weight = (
            _number(product.length_cm)
            * _number(product.width_cm)
            * _number(product.height_cm)
            / 6000.0
        )
        display_weight = next((
            value for value in (
                _number(product.lingxing_gross_weight_kg),
                _number(getattr(product, "cost_table_weight_kg", None)),
                _number(product.lingxing_box_weight_kg),
                volume_weight,
            )
            if value > 0
        ), 0.0)
        display_weight = round(display_weight, 6)
        if display_weight > 0 and _number(product.weight_kg) != display_weight:
            product.weight_kg = display_weight
            display_weight_updated += 1

    stats = {
        "products": len(products),
        "name_matched": matched,
        "dims_updated": dims_updated,
        "direct_weight_updated": direct_weight_updated,
        "box_weight_updated": box_weight_updated,
        "display_weight_updated": display_weight_updated,
        # 兼容旧统计字段
        "weight_updated": direct_weight_updated + box_weight_updated,
        "ambiguous": ambiguous,
        "unresolved": unresolved,
    }
    await session.commit()
    return stats
