"""末级类目抽取 + 「品名包含末级类目」判定（纯函数，可离线单测）。

口径（2026-12-29 用户定）：
- 末级类目 = 一级/二级/三级里**最后一个非空值**；`空 / ／ - — －` 视为未填。
- 合格 = 品名包含任一末级类目（忽略全半角 / 空白 / 大小写）；**不剃** `+B0…` 后缀。
- 只检查序号 ≥ 起始序号、且品名非空的记录。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models.name_check import AssignRecord, LeafCategory, NameIssue
from ..utils.sheet_cells import cell_text
from ..utils.text_normalize import normalize

__all__ = [
    "BLANK_MARKS",
    "NO_LEAF_REASON",
    "category_rows",
    "check_names",
    "diagnose",
    "leaf_categories",
    "match_leaf",
]

BLANK_MARKS = frozenset({"", "/", "／", "-", "—", "－", "无"})
# 不合格原因（写进 `NameIssue.reason`，消息文案直接展示）。
NO_LEAF_REASON = "品名未包含产品分类表任一末级类目"
_LEVELS = ("一级类目", "二级类目", "三级类目")
_LEVEL_LABELS = ("一级", "二级", "三级")
_HEADER_SCAN_ROWS = 5
# 用字一致的最小长度（太短的类目容易误报）。
_SAME_CHARS_MIN = 3


def _header(grid: Sequence[Sequence[Any]]) -> tuple[int, dict[str, int]]:
    """找表头行（含「一级类目」的那行）与三级类目列索引。

    Args:
        grid: 已 `fill_merges` 的表数据（0 基）。

    Returns:
        `(表头行 0 基索引, {列名: 列索引})`。

    Raises:
        ValueError: 前几行里找不到三级类目表头（表结构变了）。
    """
    for row_index, row in enumerate(grid[:_HEADER_SCAN_ROWS]):
        columns: dict[str, int] = {}
        for index, cell in enumerate(row):
            text = cell_text(cell)
            for hint in _LEVELS:
                if hint not in columns and text.startswith(hint):
                    columns[hint] = index
        if len(columns) == len(_LEVELS):
            return row_index, columns
    raise ValueError("产品分类表找不到表头（一级类目 / 二级类目 / 三级类目）")


def category_rows(grid: Sequence[Sequence[Any]]) -> tuple[LeafCategory, ...]:
    """每一行的类目路径（不去重，查原因用）。

    Args:
        grid: 产品分类表网格（调用方先 `fill_merges`）。

    Returns:
        每行一个 `LeafCategory`（`text` 为该行末级类目）；空行不要。

    Raises:
        ValueError: 表头缺三级类目列。
    """
    if not grid:
        return ()
    rows = [list(row) for row in grid]
    row_index, columns = _header(rows)
    out: list[LeafCategory] = []
    for offset, row in enumerate(rows[row_index + 1 :], start=row_index + 2):
        levels = [
            cell_text(row[columns[hint]]) if columns[hint] < len(row) else ""
            for hint in _LEVELS
        ]
        filled = [value for value in levels if value not in BLANK_MARKS]
        if not filled:
            continue
        out.append(
            LeafCategory(
                levels=(levels[0], levels[1], levels[2]), text=filled[-1], row_no=offset
            )
        )
    return tuple(out)


def leaf_categories(grid: Sequence[Sequence[Any]]) -> tuple[LeafCategory, ...]:
    """抽出去重后的末级类目（保持首次出现顺序）。

    Args:
        grid: 产品分类表网格（调用方先 `fill_merges`，否则合并区只有首行有值）。

    Returns:
        末级类目元组；同一末级类目只留第一条。
    """
    leaves: list[LeafCategory] = []
    seen: set[str] = set()
    for row in category_rows(grid):
        key = normalize(row.text)
        if not key or key in seen:
            continue
        seen.add(key)
        leaves.append(row)
    return tuple(leaves)


def match_leaf(
    product_name: str, leaves: Sequence[LeafCategory]
) -> LeafCategory | None:
    """品名命中哪个末级类目（包含即可）。

    Args:
        product_name: 新品分配表的品名原文。
        leaves: 末级类目集合。

    Returns:
        命中的末级类目；一个都没命中返回 None。
    """
    text = normalize(product_name)
    if not text:
        return None
    for leaf in leaves:
        key = normalize(leaf.text)
        if key and key in text:
            return leaf
    return None


def _hit_non_leaf(
    text: str, rows: Sequence[LeafCategory], leaf_texts: set[str]
) -> tuple[str, int] | None:
    """品名包含的**最长非末级**类目（一级/二级）。

    Returns:
        `(类目名, 层级下标 0/1)`；没命中返回 None。
    """
    best = ("", "", 0)
    for depth in (0, 1):
        for row in rows:
            name = row.levels[depth]
            key = normalize(name)
            if not key or key in leaf_texts or key not in text:
                continue
            if len(key) > len(best[0]):
                best = (key, name, depth)
    key, name, depth = best
    return (name, depth) if key else None


def _same_chars_leaf(text: str, leaves: Sequence[LeafCategory]) -> str | None:
    """用字全在品名里、但顺序/写法不同（所以不算完整包含）的末级类目。"""
    chars = set(text)
    hits = [
        leaf.text
        for leaf in leaves
        if len(leaf.text) >= _SAME_CHARS_MIN and set(normalize(leaf.text)) <= chars
    ]
    if not hits:
        return None
    hits.sort(key=len, reverse=True)
    return hits[0]


def diagnose(
    product_name: str,
    leaves: Sequence[LeafCategory],
    rows: Sequence[LeafCategory] = (),
) -> str:
    """拼不合格原因（尽量具体，能看出该怎么改）。

    优先级：
    1. 与某个末级类目**用字一致但顺序/写法不同**（未按类目命名）；
    2. 品名命中了**非末级**类目（一级/二级）→ 直接写命中哪层、请用末级类目命名；
    3. 都不沾 → 只给通用原因 `NO_LEAF_REASON`。

    Args:
        product_name: 品名原文。
        leaves: 末级类目集合。
        rows: 全部类目行（`category_rows`）；不传时只能给出通用原因。

    Returns:
        原因文本。
    """
    text = normalize(product_name)
    same = _same_chars_leaf(text, leaves)
    if same is not None:
        return (
            f"品名与末级类目「{same}」用字相同但顺序/写法不同，"
            "请按类目名称顺序命名"
        )
    leaf_texts = {normalize(leaf.text) for leaf in leaves}
    hit = _hit_non_leaf(text, rows, leaf_texts) if rows else None
    if hit is not None:
        name, depth = hit
        return (
            f"品名命中了{_LEVEL_LABELS[depth]}类目「{name}」，"
            "但它不是末级类目，请用末级类目命名"
        )
    return NO_LEAF_REASON


def check_names(
    records: Sequence[AssignRecord],
    leaves: Sequence[LeafCategory],
    *,
    start_index: int = 1,
    rows: Sequence[LeafCategory] = (),
) -> tuple[int, tuple[NameIssue, ...]]:
    """按序号范围检查品名。

    Args:
        records: 新品分配表记录（`index` 1 基）。
        leaves: 末级类目集合。
        start_index: 起始记录序号（含）；小于它的记录不检查。
        rows: 全部类目行（`category_rows`），传给 `diagnose` 生成更具体的原因。

    Returns:
        `(实际检查的品名条数, 不合格清单)`。
    """
    checked = 0
    issues: list[NameIssue] = []
    for record in records:
        if record.index < start_index or not record.product_name.strip():
            continue
        checked += 1
        if match_leaf(record.product_name, leaves) is None:
            issues.append(
                NameIssue(
                    record_id=record.record_id,
                    index=record.index,
                    product_name=record.product_name,
                    developer=record.developer,
                    reason=diagnose(record.product_name, leaves, rows),
                )
            )
    return checked, tuple(issues)
