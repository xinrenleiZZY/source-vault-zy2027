"""飞书电子表格单元格取值：文本 / 空标记 / WPS 图片 token / 链接 / 合并区填充。

这些函数原来内嵌在 `pipelines/taxonomy_index.py` 里；因为定时任务还要在
`taxonomy_index` 里多取「操作人」「采购对接表模板链接」两列，把那文件顶到
300 行上限，所以下沉到这里，两边共用。
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from .text_normalize import normalize

__all__ = [
    "EMPTY_MARKS",
    "cell_text",
    "cell_url",
    "fill_merges",
    "first_file_token",
    "is_blank_level",
]

EMPTY_MARKS = frozenset({"", "/", "／", "-", "—", "－", "无"})

_URL_RE = re.compile(r"https?://[^\s\"'<>）)】]+", re.IGNORECASE)


def cell_text(value: Any) -> str:
    """把单元格值转成去空白字符串。

    Args:
        value: 原始单元格值（str / dict 富文本 / 富文本列表）。

    Returns:
        字符串；None 返回空串。
    """
    if value is None:
        return ""
    if isinstance(value, Mapping):
        return str(value.get("text") or "").strip()
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "".join(cell_text(item) for item in value).strip()
    return str(value).strip()


def is_blank_level(value: Any) -> bool:
    """判断某级类目是否视为「空」。

    Args:
        value: 单元格值。

    Returns:
        命中空标记返回 True。
    """
    return normalize(cell_text(value)) in EMPTY_MARKS


def first_file_token(value: Any) -> str:
    """从「产品效果图」单元格里取第一张图的 fileToken。

    实测结构：`{"fileToken": "Ww1...", "type": "embed-image", ...}`，
    兼容列表形式（多图时取第一张带 token 的）。

    Args:
        value: 原始单元格值。

    Returns:
        fileToken；取不到返回空串。
    """
    if isinstance(value, Mapping):
        token = value.get("fileToken")
        return token if isinstance(token, str) else ""
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            token = first_file_token(item)
            if token:
                return token
    return ""


def cell_url(value: Any) -> str:
    """从单元格（富文本 / 超链接对象）里抠出第一个 http(s) 链接。

    Args:
        value: 原始单元格值。

    Returns:
        链接文本；没有返回空串。
    """
    if isinstance(value, Mapping):
        for key in ("link", "url", "text"):
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                found = cell_url(item)
                if found:
                    return found
        return ""
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            found = cell_url(item)
            if found:
                return found
        return ""
    if isinstance(value, str):
        match = _URL_RE.search(value)
        return match.group(0) if match else ""
    return ""


def fill_merges(grid: list[list[Any]], merges: Sequence[Sequence[int]]) -> None:
    """把合并区锚点值扩散到整个区域（原地修改）。

    Args:
        grid: 已转成 list 的表数据（0-based）。
        merges: `[startRow, startCol, rowCount, colCount]` 列表。
    """
    for item in merges:
        start_row, start_col, row_span, col_span = (int(x) for x in item)
        if start_row >= len(grid) or start_col >= len(grid[start_row]):
            continue
        anchor = grid[start_row][start_col]
        for r in range(start_row, min(start_row + row_span, len(grid))):
            for c in range(start_col, min(start_col + col_span, len(grid[r]))):
                grid[r][c] = anchor
