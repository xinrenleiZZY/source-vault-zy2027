"""固定搭配（G 列）文本切分。

G 列是自由文本，实测有 5 种分隔符混用，且括号里是**可选**配件组。
必需项与可选项必须分开：可选项不参与「配件集合相等」判定，只用于
「若出现则必须有图片依据」的核对。
"""

from __future__ import annotations

import re
from typing import Sequence

from ..utils.text_normalize import normalize
from .ruleset import Ruleset

__all__ = ["split_bundle", "split_bundle_optional"]

# `normalize` 会把全角括号 NFKC 成半角，所以实际生效的是 `()`；两个都试是为了兜底。
_BUNDLE_BRACKETS = ("（）", "()")


def _split_bracket(body: str) -> tuple[str, tuple[str, ...]]:
    """抽走括号里的可选配件组，返回剩余文本。

    Args:
        body: 已归一化的 G 列文本。

    Returns:
        `(去掉括号后的文本, 可选配件名元组)`。
    """
    optional: list[str] = []
    out = body
    for left, right in _BUNDLE_BRACKETS:
        while True:
            start = out.find(left)
            if start < 0:
                break
            end = out.find(right, start + 1)
            chunk = out[start + 1 : end] if end > start else out[start + 1 :]
            for part in re.split(r"[/／]", chunk):
                name = part.strip()
                if name and name not in optional:
                    optional.append(name)
            out = out[:start] + " " + (out[end + 1 :] if end > start else "")
    return out, tuple(optional)


def _split_plain(body: str, rules: Ruleset) -> tuple[str, ...]:
    """按分隔符切分并去重（保持出现顺序）。

    Args:
        body: 已归一化的文本。
        rules: 规则视图。

    Returns:
        配件名元组。
    """
    separators = "".join(
        re.escape(sep) for sep in rules.classifier.get("bundle_separators", ["+"])
    )
    parts: Sequence[str] = [
        part.strip() for part in re.split(f"[{separators}]+", body) if part.strip()
    ]
    out: list[str] = []
    for part in parts:
        if part not in out:
            out.append(part)
    return tuple(out)


def split_bundle(text: str, rules: Ruleset) -> tuple[str, ...]:
    """把 G 列切成**必需**配件名。

    Args:
        text: G 列原文。
        rules: 规则视图（提供分隔符与空标记配置）。

    Returns:
        去重后的必需配件名；空输入或纯空标记返回空元组。
    """
    raw = normalize(text)
    if not raw or raw in rules.classifier.get("empty_level_marks", []):
        return ()
    body, _optional = _split_bracket(raw)
    return _split_plain(body, rules)


def split_bundle_optional(text: str, rules: Ruleset) -> tuple[str, ...]:
    """取出 G 列括号里的**可选**配件组。

    例：`灯笼+（纸球/螺旋挂/扇花）` → `('纸球', '螺旋挂', '扇花')`。

    Args:
        text: G 列原文。
        rules: 规则视图。

    Returns:
        去重后的可选配件名元组。
    """
    raw = normalize(text)
    if not raw:
        return ()
    _body, optional = _split_bracket(raw)
    return optional
