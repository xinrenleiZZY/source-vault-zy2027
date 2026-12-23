"""配件类别归一：把「造型 + 类别」的配件名归到类别词。

用户 2026-12-22 定：类目名不写具体造型，配件只用类别词（`茶壶挂坠` → `挂坠`）。
比对固定搭配时同口径，否则 `茶壶挂坠` ≠ `南瓜挂坠` 会把同一个类目又拆碎。
类别后缀表在 `classifier.json` 的 `accessory_category_suffixes`。
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from ..models import BundleItem
from ..utils.text_normalize import norm_key

__all__ = ["bundle_text", "category_key", "category_keys", "suffixes_of"]


def suffixes_of(rules: Any) -> tuple[str, ...]:
    """读配件类别后缀表（已归一，长词在前优先匹配）。

    Args:
        rules: 规则视图。

    Returns:
        类别后缀元组；未配置时为空。
    """
    raw = rules.classifier.get("accessory_category_suffixes", ()) or ()
    keys = {norm_key(str(word)) for word in raw if word}
    return tuple(sorted((key for key in keys if key), key=len, reverse=True))


def category_key(key: str, suffixes: Sequence[str]) -> str:
    """把一个已归一的配件名归到类别词（`茶壶挂坠` → `挂坠`）。

    Args:
        key: 已 `norm_key` 的配件名。
        suffixes: 已归一的类别后缀（长词在前）。

    Returns:
        类别词；没有命中类别后缀时原样返回。
    """
    for suffix in suffixes:
        if key != suffix and key.endswith(suffix):
            return suffix
    return key


def category_keys(keys: Iterable[str], suffixes: Sequence[str]) -> set[str]:
    """集合版归一（两个不同造型的同类配件会合并成一项，这是有意的）。

    Args:
        keys: 已归一的配件名集合。
        suffixes: 类别后缀。

    Returns:
        归一后的集合。
    """
    return {category_key(key, suffixes) for key in keys}


def bundle_text(
    items: Sequence[BundleItem],
    *,
    suffixes: Sequence[str] = (),
    colors: Sequence[str] = (),
) -> str:
    """把配件拼成 G 列文本（去颜色词 + 「造型+类别」归成类别词 + 去重）。

    Args:
        items: 已核对的配件。
        suffixes: 配件类别后缀（`茶壶挂坠` → `挂坠`）；空 = 不归一。
        colors: 颜色词（`红色卡片` → `卡片`）；空 = 不去色。

    Returns:
        `配件A+配件B`；空输入返回空串（调用方按「G 留空」处理）。
    """
    names: list[str] = []
    for item in items:
        text = item.name
        for word in colors:
            if word and word in text:
                text = text.replace(word, "")
        text = text.strip() or item.name
        key = norm_key(text)
        kind = category_key(key, suffixes) if suffixes else key
        name = text if kind == key else kind
        if name and name not in names:
            names.append(name)
    return "+".join(names)
