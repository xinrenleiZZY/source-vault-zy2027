"""写回飞书表格：只动 C / D / E / G，按列聚合后逐列写。

铁律（方案 §8.1 / §9）：
- **只写四列**：C 一级 / D 二级 / E 三级 / G 固定搭配；`F/K/H/I/J/L` 一律不碰。
- **只写「一级为空」的组内行** —— 候选行来自 `taxonomy_index` 的 `pending_groups`，
  写之前再用 `skip_filled=True` 兜一层，已有内容的格子绝不被覆盖。
- **写前核对表头**：`expect_header` 认错页签或列就一个格子都不写。
- **默认 `dry_run=True`**：先试算，看完再落盘。
- 配件用半角 `+` 连接，顺序不敏感。

本模块不判断「该不该写」，那是 `gate.py` 的事；这里只负责写到对的位置、写对的值。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from ..models import ClassificationPlan, Decision
from .accessory_kind import suffixes_of
from .bundle_builder import bundle_text
from .ruleset import Ruleset

__all__ = [
    "ColumnPlan",
    "WritebackReport",
    "build_columns",
    "resolve_target",
    "write_plans",
]

# 列键 → 表头文字。写前核对这两个，认错列时宁可一格不写。
_HEADER_OF: dict[str, str] = {
    "level1": "一级类目",
    "level2": "二级类目",
    "level3": "三级类目",
    "bundle": "固定搭配",
}

_WRITABLE = (
    Decision.REUSED,
    Decision.PROPOSE_LOWER_LEVEL,
    Decision.DUPLICATE,
    Decision.NEEDS_REVIEW,
)


@dataclass(frozen=True)
class ColumnPlan:
    """一列的待写内容。

    Attributes:
        column: 列字母，如 `C`。
        header: 该列应有的表头文字。
        cells: `行号 → 值`；空值不进这里。
    """

    column: str
    header: str
    cells: Mapping[int, str]


@dataclass(frozen=True)
class WritebackReport:
    """一次写回的结果汇总。

    Attributes:
        dry_run: 是否只是试算。
        per_column: 列字母 → 该列 `write_column_by_row` 的原始统计。
    """

    dry_run: bool
    per_column: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    @property
    def planned(self) -> int:
        """所有列合计计划写入的格子数。"""
        return sum(int(item.get("planned", 0)) for item in self.per_column.values())

    @property
    def written(self) -> int:
        """实际写入的格子数（`dry_run` 时为 0）。"""
        return sum(int(item.get("written", 0)) for item in self.per_column.values())

    @property
    def skipped(self) -> int:
        """因已有内容而跳过的格子数。"""
        return sum(int(item.get("skipped", 0)) for item in self.per_column.values())

    @property
    def mismatches(self) -> int:
        """回读校验发现的差异**条数**（包内返回的是明细列表，不是数字）。"""
        total = 0
        for item in self.per_column.values():
            found = item.get("mismatches") or ()
            total += len(found)
        return total

    @property
    def ok(self) -> bool:
        """没有任何差异。"""
        return self.mismatches == 0


def build_columns(
    plans: Sequence[ClassificationPlan],
    *,
    rules: Ruleset,
    only_unclassified: bool = True,
) -> tuple[ColumnPlan, ...]:
    """把分类计划摊平成「每列一组 `{行号: 值}`」。

    Args:
        plans: 本次产出的全部分类计划。
        rules: 规则视图（读 `writeback_columns` / `header_row`）。
        only_unclassified: 只处理可写的决策（复用 / 新拟下级 / 与表内重复 / 待复核，默认 True）。

    Returns:
        按 C/D/E/G 顺序排列的四列；某列没有内容时也返回（`cells` 为空）。
    """
    mapping: Mapping[str, str] = rules.classifier.get("writeback_columns", {})
    suffixes = suffixes_of(rules)
    colors = tuple(
        sorted(
            (str(word) for word in rules.classifier.get("color_words", ()) or () if word),
            key=len,
            reverse=True,
        )
    )
    buckets: dict[str, dict[int, str]] = {key: {} for key in _HEADER_OF}
    for plan in plans:
        if plan.category is None:
            continue
        if only_unclassified and plan.decision not in _WRITABLE:
            continue
        if not plan.group_rows:
            continue
        values = {
            "level1": plan.category.level1,
            "level2": plan.category.level2 or "/",
            "level3": plan.category.level3 or "/",
            "bundle": bundle_text(plan.bundle_items, suffixes=suffixes, colors=colors),
        }
        for key, value in values.items():
            if not value:
                continue
            for row in plan.group_rows:
                buckets[key][int(row)] = value
    columns: list[ColumnPlan] = []
    for key in _HEADER_OF:
        column = str(mapping.get(key, ""))
        if not column:
            continue
        columns.append(
            ColumnPlan(column=column, header=_HEADER_OF[key], cells=dict(buckets[key]))
        )
    return tuple(columns)


def _column_index(letter: str) -> int:
    """列字母转 0 基索引（`C` → 2）。"""
    index = 0
    for char in letter.upper():
        index = index * 26 + (ord(char) - 64)
    return index - 1


def resolve_target(
    document: Any,
    *,
    rules: Ruleset,
    header_row: int | None = None,
) -> tuple[str, str, dict[str, str]]:
    """从 `OnlineTableDocument` 里取 `(spreadsheet_token, sheet_id, headers)`。

    ⚠️ **不能用 `parse_link(url)`**：项目表是 wiki 链接，`parse_link` 只给出
    wiki 节点 token（`path_kind='wiki'`、`sheet_ids=()`），拿它写表不对。
    真实表格 token 在 `document.source['obj_token']` 里（实测
    `XnCrs6qW9hACXltOJJjcFQgmn5d`）。

    ⚠️ **表头不能用 `document.tables[0].header`**：那是第 1 行的 URL 行
    （包内 `metadata.header_row` 报 1 也是错的）。真表头在 `values[1]`
    （本项目 `header_row=2`），且 G 列表头是长句而不只是「固定搭配」。

    Args:
        document: `FeishuOnlineTableReader.read()` 的返回值。
        rules: 规则视图（读 `writeback_columns` / `header_row`）。
        header_row: 覆盖表头行号；None 时读配置。

    Returns:
        `(token, sheet_id, {列字母: 真实表头文字})`。

    Raises:
        ValueError: 取不到 token 或页签 id。
    """
    source = getattr(document, "source", None) or {}
    token = str(source.get("obj_token") or "")
    tables = getattr(document, "tables", ()) or ()
    sheet_id = str(getattr(tables[0], "id", "")) if tables else ""
    if not token or not sheet_id:
        raise ValueError(f"取不到写回目标（obj_token={token!r} sheet_id={sheet_id!r}）")

    mapping: Mapping[str, str] = rules.classifier.get("writeback_columns", {})
    row_no = int(header_row if header_row is not None else rules.classifier.get("header_row", 2))
    values = getattr(tables[0], "values", ()) or ()
    header_values = values[row_no - 1] if len(values) >= row_no else ()
    headers: dict[str, str] = {}
    for letter in {str(v) for v in mapping.values() if v}:
        index = _column_index(letter)
        headers[letter] = str(header_values[index]).strip() if index < len(header_values) else ""
    return token, sheet_id, headers


def write_plans(
    writer: Any,
    *,
    document: Any,
    columns: Sequence[ColumnPlan],
    rules: Ruleset,
    dry_run: bool = True,
) -> WritebackReport:
    """逐列写回。

    Args:
        writer: `SpreadsheetWriter` 实例。
        document: 同一个 `reader.read()` 的结果（从中取 token / sheet_id / 真实表头）。
        columns: `build_columns` 的产物。
        rules: 规则视图（读 `header_row`）。
        dry_run: 是否只试算；默认 True。

    Returns:
        各列统计汇总。
    """
    token, sheet_id, headers = resolve_target(document, rules=rules)
    header_row = int(rules.classifier.get("header_row", 2))
    reports: dict[str, Mapping[str, Any]] = {}
    for column in columns:
        if not column.cells:
            reports[column.column] = {"planned": 0, "written": 0, "skipped": 0, "mismatches": 0}
            continue
        reports[column.column] = writer.write_column_by_row(
            token,
            sheet_id,
            column.column,
            dict(column.cells),
            skip_filled=True,
            dry_run=dry_run,
            verify=True,
            expect_header=headers.get(column.column) or None,
            header_row=header_row,
        )
    return WritebackReport(dry_run=dry_run, per_column=reports)
