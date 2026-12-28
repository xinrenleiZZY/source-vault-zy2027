"""视觉事实分段解析：从 7 段文本里取「无法确认」「可见配件」两段的名称。

`bundle_builder` 的固定搭配核对与 `product_accessories` 都靠这里取名单，
单独成文件是为了让 `bundle_builder` 不超 300 行。
"""

from __future__ import annotations

import re

from ..utils.text_normalize import norm_key, strip_markdown_prefix

__all__ = ["unconfirmed_names", "visible_accessory_names"]

# 视觉「无法确认」段的标签（取配件时要拿它当切分点）。
_UNCONFIRMED_LABEL = "无法确认"
# 视觉「可见配件」段的标签。
_VISIBLE_ACCESSORY_LABEL = "可见配件"
# 配件名尾巴上的数量（`磁吸贴×1`、`纸球2个`）。
_COUNT_TAIL_RE = re.compile(
    r"\s*(?:[×xX*]\s*\d+|\d+\s*(?:个|条|张|份|片|只|套|对|包|颗|支|pcs|sets?))\s*$",
    re.I,
)
# 这些写法表示「没有」而不是配件名。
_EMPTY_NAMES = frozenset({"无", "没有", "none"})


def _section_names(
    facts: str, label: str, *, strip_count: bool = False
) -> tuple[str, ...]:
    """取视觉事实里以 `label` 开头那一段的名称（已归一、去重）。

    Args:
        facts: 视觉节点的原始事实文本。
        label: 段落标签（如「无法确认」「可见配件」）。
        strip_count: 是否剔掉名称尾巴上的数量（`磁吸贴×1`）。

    Returns:
        归一后的名称元组；无此段或写「无」时为空。
    """
    if not facts:
        return ()
    out: dict[str, None] = {}
    for line in facts.splitlines():
        probe = strip_markdown_prefix(line.strip())
        if not probe.startswith(label):
            continue
        body = probe[len(label) :]
        body = body.lstrip("：: ") if not body.lstrip().startswith("（") else body
        body = body.split("：", 1)[-1].split(":", 1)[-1]
        for part in body.replace("，", "、").replace(",", "、").split("、"):
            name = _COUNT_TAIL_RE.sub("", part.strip()) if strip_count else part
            key = norm_key(name)
            if key and key not in _EMPTY_NAMES:
                out[key] = None
    return tuple(out)


def unconfirmed_names(facts: str) -> tuple[str, ...]:
    """取视觉「无法确认」段里点名的配件（已归一、去重）。

    这一段写的是「采购表有、图上没找到」的名称；它们不得进固定方案。

    Args:
        facts: 视觉节点的原始事实文本。

    Returns:
        归一后的名称元组；无此段或写「无」时为空。
    """
    return _section_names(facts, _UNCONFIRMED_LABEL)


def visible_accessory_names(facts: str) -> tuple[str, ...]:
    """取视觉「可见配件」段里的配件名（剔掉数量尾巴）。

    Args:
        facts: 视觉节点的原始事实文本。

    Returns:
        归一后的名称元组；无此段或写「无」时为空。
    """
    return _section_names(facts, _VISIBLE_ACCESSORY_LABEL, strip_count=True)
