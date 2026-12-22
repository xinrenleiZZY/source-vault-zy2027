"""单元格文本归一化（无状态，跨层共用）。

源表里的单元格可能是 str / int / float / None（飞书空单元格返回 null），
统一先用 `text_of` 过一遍，避免 `None.strip()` 这类炸点。
"""

from __future__ import annotations

import re
from typing import Any

ZERO_WIDTH = ("\u200b", "\ufeff")
FULLWIDTH_SPACE = "\u3000"
_FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")
_NEWLINE_RE = re.compile(r"\r\n|\r")
_WHITESPACE_RE = re.compile(r"\s+")


def text_of(value: Any) -> str:
    """把单元格值转成干净文本。

    Args:
        value: 单元格原值（可能是 None / int / float / str）。

    Returns:
        去首尾空白、清掉零宽字符、全角空格与全角数字归一后的文本。
    """
    if value is None:
        return ""
    text = str(value).translate(_FULLWIDTH_DIGITS)
    for char in ZERO_WIDTH:
        text = text.replace(char, "")
    return text.replace(FULLWIDTH_SPACE, " ").strip()


def compact(value: Any) -> str:
    """压成便于比对的键（去掉所有空白与换行）。

    Args:
        value: 单元格原值。

    Returns:
        无空白文本。
    """
    return _WHITESPACE_RE.sub("", text_of(value))


def multiline(value: Any) -> str:
    """保留换行但把 `\\r\\n` / `\\r` 统一成 `\\n`。

    Args:
        value: 单元格原值。

    Returns:
        归一化换行后的文本。
    """
    return _NEWLINE_RE.sub("\n", text_of(value))


def is_blank(value: Any) -> bool:
    """是否空单元格。

    Args:
        value: 单元格原值。

    Returns:
        空或只有空白返回 True。
    """
    return text_of(value) == ""


def to_int(value: Any) -> int | None:
    """尽量转成整数（表里 年份 / 月份 可能是数字或文本）。

    Args:
        value: 单元格原值。

    Returns:
        整数；无法转换返回 None。
    """
    text = text_of(value)
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None
