"""固定搭配的单项判定规则（从 `bundle_builder` 拆出，只做「这一项留不留」）。

判定顺序固定为：**产品本体 → 泛化词 → 辅材 → 来源标记**。
`bundle_builder` 负责遍历与汇总，这里只回答单个配件名该怎么处理。
"""

from __future__ import annotations

from typing import Collection, Sequence

from ..models import BundleSource
from ..utils.text_normalize import norm_key
from .ruleset import Ruleset

__all__ = [
    "REASON_AUXILIARY",
    "REASON_GENERIC",
    "REASON_NOT_VISIBLE",
    "REASON_NO_SOURCE",
    "REASON_SUBJECT",
    "REASON_UNCONFIRMED",
    "auxiliary_terms",
    "classify",
    "generic_terms",
]

REASON_GENERIC = "泛化词（包装/说明类），不算产品构成"
REASON_AUXILIARY = "辅材（绑扎/固定用），不算产品构成"
REASON_NO_SOURCE = "采购表与图片事实都没有，属纯推断"
REASON_SUBJECT = "产品本体（与一级类目同名），不算配件"
REASON_UNCONFIRMED = "图片「无法确认」里列了它（图上没看到），不算产品构成"
REASON_NOT_VISIBLE = "图片可见段里没有它（图上没看到），不算产品构成"


def generic_terms(rules: Ruleset) -> set[str]:
    """泛化词集合（已 `norm_key` 归一，整项相等判定）。

    Args:
        rules: 规则视图（取 `generic_bundle_words`）。

    Returns:
        归一化后的泛化词集合。
    """
    return {norm_key(str(word)) for word in rules.classifier.get("generic_bundle_words", [])}


def auxiliary_terms(rules: Ruleset) -> tuple[str, ...]:
    """辅材词根（已归一，**包含即算**）。

    用包含判定是因为采购表写的是「白色蜡线」「14 个回形针」这类带颜色/数量的形式，
    整项相等拦不住。

    Args:
        rules: 规则视图（取 `auxiliary_bundle_words`）。

    Returns:
        已归一化的词根元组。
    """
    words = rules.classifier.get("auxiliary_bundle_words", ()) or ()
    return tuple(key for key in (norm_key(str(word)) for word in words) if key)


def _is_auxiliary(name: str, terms: Sequence[str]) -> bool:
    """是否为绑扎/固定类辅材。

    Args:
        name: 配件名。
        terms: `auxiliary_terms` 的结果。

    Returns:
        命中任一辅材词根即 True。
    """
    key = norm_key(name)
    return bool(key) and any(term in key for term in terms)


def _appears(name: str, text: str) -> bool:
    """归一化后判断 `name` 是否出现在 `text` 里。"""
    key = norm_key(name)
    return bool(key) and key in norm_key(text)


def _match_purchase(name: str, purchase: set[str]) -> bool:
    """在采购表配件集合里找 `name`（整项相等，或只有一方带数量时包含）。"""
    key = norm_key(name)
    if not key:
        return False
    if key in purchase:
        return True
    return any(key in term or term in key for term in purchase if len(term) >= 2)


def _in_unconfirmed(name: str, unconfirmed: Collection[str]) -> bool:
    """视觉「无法确认」段里是否点名了这个配件（两边任意包含即算）。"""
    key = norm_key(name)
    if not key:
        return False
    return any(
        key == term or (len(term) >= 2 and term in key) or (len(key) >= 2 and key in term)
        for term in unconfirmed
    )


def classify(
    name: str,
    *,
    purchase: set[str],
    scope: str,
    generic: set[str],
    auxiliary: Sequence[str],
    subject: str = "",
    unconfirmed: Collection[str] = (),
) -> tuple[BundleSource | None, str]:
    """判定单个配件该不该写进 G 列。

    判定顺序：产品本体 → 泛化词 → 辅材 → 视觉无法确认 → 来源标记。

    采购表是固定方案的主清单；图片用于核对名称、补充采购表漏列项目。
    **图片可见段里没有的项一律剔除**（2026-12-21 用户口径：图上没看到就不算搭配）；
    `scope` 为空（拿不到图片事实）时退回旧口径：采购表有且未列入「无法确认」就保留。

    Args:
        name: 配件名。
        purchase: 采购表配件集合（已归一）。
        scope: 可作证据的图片事实文本。
        generic: 泛化词集合。
        auxiliary: 辅材词根。
        subject: 产品本体名（一级类目名），同名项一律不写进 G 列。
        unconfirmed: 视觉「无法确认」段里点名的配件（已归一）。

    Returns:
        `(source, "")` 表示保留；`(None, reason)` 表示丢弃。
    """
    key = norm_key(name)
    body = norm_key(subject)
    if body and key == body:
        return None, REASON_SUBJECT
    if key in generic:
        return None, REASON_GENERIC
    if _is_auxiliary(name, auxiliary):
        return None, REASON_AUXILIARY
    in_image = _appears(name, scope)
    if not in_image and _in_unconfirmed(name, unconfirmed):
        return None, REASON_UNCONFIRMED
    if scope and not in_image:
        return None, REASON_NOT_VISIBLE
    in_purchase = _match_purchase(name, purchase)
    if not in_image and not in_purchase:
        return None, REASON_NO_SOURCE
    if in_image and in_purchase:
        return BundleSource.BOTH, ""
    if in_purchase:
        return BundleSource.PURCHASE_SHEET, ""
    return BundleSource.IMAGE_FACT, ""
