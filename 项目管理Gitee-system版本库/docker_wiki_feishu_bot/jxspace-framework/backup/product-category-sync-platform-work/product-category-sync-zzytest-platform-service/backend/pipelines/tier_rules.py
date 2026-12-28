"""手环族的数量档位规则（2026-12-21 用户定：只有「手环」这一族适用）。

表内按数量分档：`手环100pcs` ↔ 固定搭配 `102条手环`（编号差恒为 2）。
本产品采购 146 条 → 表内没有这一档 → 新建 `手环144pcs`（146 − 2）。
品名里**带单位**的数量（`200个` / `100pcs`）优先且不減；「开学100天」的 100 不算数量。
其它一级（相框 / 贺卡 …）数量不作差异，禁止套用本规则。
"""

from __future__ import annotations

import re
from typing import Any, Sequence

from ..models import CategoryPath, ProductDraft
from ..utils.text_normalize import norm_key
from .plan_checks import path_key

__all__ = [
    "TIER_FAMILIES",
    "is_tier_family",
    "tier_conflict",
    "tier_number",
    "tier_purchase_count",
    "tier_target",
]

TIER_FAMILIES = ("手环",)
# 二级名里的 pcs 数 = 条数 − 2。
_TIER_OFFSET = 2
# 固定搭配 / 采购表里的条数：`102条手环` / `146条手环`。
_TIER_COUNT_RE = re.compile(r"(\d+)\s*条")
# 品名里**带单位**的数量：`100pcs` / `200个` / `120个装`。
_TIER_NAME_RE = re.compile(r"(\d+)\s*(?:pcs|个装|个|条|件)", re.IGNORECASE)
# 二级名里的数量：`手环144pcs`。
_TIER_PCS_RE = re.compile(r"(\d+)\s*pcs", re.IGNORECASE)


def is_tier_family(level1: str) -> bool:
    """这个一级是否按数量分档（目前只有「手环」）。

    Args:
        level1: 一级类目名。

    Returns:
        True 表示该一级下的二级按数量分档。
    """
    return norm_key(level1) in {norm_key(name) for name in TIER_FAMILIES}


def tier_purchase_count(content_lines: Sequence[str]) -> int | None:
    """采购表里的条数（`146条手环` → 146）。

    Args:
        content_lines: 采购内容原文行。

    Returns:
        条数；找不到返回 None。
    """
    match = _TIER_COUNT_RE.search("\n".join(content_lines or ()))
    return int(match.group(1)) if match else None


def tier_target(product_name: str, content_lines: Sequence[str]) -> int | None:
    """手环族新建二级的目标 pcs 数。

    品名里有**带单位**的数量就直接用那个数（不減，如 `…200个…` → 200）；
    否则取采购条数 − 2（`146条手环` → 144）。

    Args:
        product_name: 产品品名。
        content_lines: 采购内容原文行。

    Returns:
        目标 pcs 数；两边都拿不到数量返回 None。
    """
    match = _TIER_NAME_RE.search(product_name or "")
    if match:
        return int(match.group(1))
    count = tier_purchase_count(content_lines)
    return None if count is None else count - _TIER_OFFSET


def tier_number(text: str) -> int | None:
    """从类目名 / 固定搭配里取数量（`手环144pcs` → 144，`102条手环` → 102）。

    Args:
        text: 二级类目名或固定搭配文本。

    Returns:
        数量；没有数字返回 None。
    """
    match = _TIER_PCS_RE.search(text or "") or _TIER_COUNT_RE.search(text or "")
    return int(match.group(1)) if match else None


def tier_conflict(result: Any, draft: ProductDraft, *, index: Any = None) -> str:
    """手环族数量档位：固定搭配条数对不上采购条数 → 换档位 / 新建。

    Args:
        result: AI 判定结果。
        draft: 采购表草稿（品名 + 采购内容行）。
        index: 类目知识库（查该行固定搭配）。

    Returns:
        冲突说明；不适用或档位对得上时为空串。
    """
    if index is None or not result.level1 or not is_tier_family(result.level1):
        return ""
    purchase = tier_purchase_count(draft.content_lines)
    target = tier_target(draft.product_name, draft.content_lines)
    if purchase is None or target is None:
        return ""
    path = CategoryPath(level1=result.level1, level2=result.level2, level3=result.level3)
    node = next((n for n in index.nodes if path_key(n.path) == path_key(path)), None)
    want = f"{result.level1}{target}pcs"
    if node is not None:
        fixed = tier_number(node.fixed_bundle or "")
        if fixed is None or fixed == purchase:
            return ""
        return (
            f"路径「{path.label()}」的数量档位对不上：该行固定搭配是 {node.fixed_bundle}，"
            f"本产品采购表是 {purchase}条手环；手环按固定搭配条数分档，没有这一档 → "
            f"新建二级「{want}」"
        )
    if tier_number(result.level2 or "") == target:
        return ""
    return (
        f"手环按数量分档：采购 {purchase} 条 → 二级名应写成「{want}」"
        "（条数 − 2；品名有带单位数量时直接用那个数，不減）"
    )
