"""汇总表的「列契约」解析（纯函数，无 IO）。

列位置**不硬编码**：每次写入前读线上表头，用**文本**定位
`年份 / 月份 / 周期 / 人员类型 / 合计 / 问题明细`；
`人员类型` 与 `合计` 之间的列全部视为模块列 —— 上游加列不用改代码。

单独成文件的理由：`summary_service.py` 加上"通知 + 重试"后会顶破 300 行上限。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from config import SUMMARY_DETAIL_NAME, SUMMARY_PREFIX_COLS, SUMMARY_TOTAL_NAME
from exceptions import SummaryStructureError
from models import ColumnPlan
from utils import text_of


def build_column_plan(header: Sequence[Any]) -> ColumnPlan:
    """从线上表头读出列契约。

    Args:
        header: 表头行（第 1 行）。

    Returns:
        列契约（前 4 列 + 模块列 + 合计 + 明细）。

    Raises:
        SummaryStructureError: 缺少必要列。
    """
    titles = [text_of(cell) for cell in header]
    try:
        prefix = tuple(titles.index(name) for name in SUMMARY_PREFIX_COLS)
        total = titles.index(SUMMARY_TOTAL_NAME)
        detail = titles.index(SUMMARY_DETAIL_NAME)
    except ValueError as exc:
        raise SummaryStructureError(
            f"汇总表表头缺列：需要 {list(SUMMARY_PREFIX_COLS)} + 模块列 + "
            f"{SUMMARY_TOTAL_NAME} + {SUMMARY_DETAIL_NAME}，实际 = {titles}"
        ) from exc
    modules = {titles[idx]: idx for idx in range(prefix[3] + 1, total)}
    return ColumnPlan(
        prefix_cols=prefix, module_cols=modules, total_col=total, detail_col=detail
    )


__all__ = ["build_column_plan"]
