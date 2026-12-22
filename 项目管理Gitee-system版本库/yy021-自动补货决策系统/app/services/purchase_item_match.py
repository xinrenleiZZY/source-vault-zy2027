# -*- coding: utf-8 -*-
"""采购单明细品名舍弃词匹配。"""

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

EXCLUDE_KEYWORDS_PARAM = "purchase_detail_name_exclude_keywords"
PRICE_THRESHOLD_PARAM = "purchase_detail_price_discard_threshold"


def split_exclude_keywords(raw) -> tuple[str, ...]:
    """拆分参数页配置的舍弃词，支持中英文逗号、分号、换行。"""
    result: list[str] = []
    seen: set[str] = set()
    for word in re.split(r"[,;，；\r\n]+", str(raw or "")):
        normalized = word.strip().casefold()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return tuple(result)


def is_excluded_purchase_detail_name(
    product_name,
    exclude_keywords: str | Iterable[str],
) -> bool:
    """采购明细品名包含任一舍弃词时返回 True。"""
    name = str(product_name or "").strip().casefold()
    if not name:
        return False
    words = (
        split_exclude_keywords(exclude_keywords)
        if isinstance(exclude_keywords, str)
        else tuple(str(word).strip().casefold() for word in exclude_keywords if str(word).strip())
    )
    return any(word in name for word in words)


def parse_price_discard_threshold(raw) -> Decimal | None:
    """解析价格舍弃阈值；空值表示不启用，非法值明确报错。"""
    text = str(raw or "").strip().replace(",", "")
    if not text:
        return None
    try:
        threshold = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"采购明细价格舍弃阈值无效: {raw}") from exc
    if threshold < 0:
        raise ValueError("采购明细价格舍弃阈值不能小于0")
    return threshold


def is_price_below_discard_threshold(price, threshold: Decimal | None) -> bool:
    """采购价格严格低于阈值时返回 True；价格缺失或无法解析时保留该明细。"""
    if threshold is None or price is None or str(price).strip() == "":
        return False
    try:
        value = Decimal(str(price).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return False
    return value < threshold


def should_discard_purchase_detail(
    product_name,
    price,
    exclude_keywords: str | Iterable[str],
    price_threshold: Decimal | None,
) -> bool:
    """品名命中舍弃词，或价格低于阈值时，该采购明细按0处理。"""
    return (
        is_excluded_purchase_detail_name(product_name, exclude_keywords)
        or is_price_below_discard_threshold(price, price_threshold)
    )
