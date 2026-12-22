"""写表计划测试（脱网）。

- 列契约**从表头文本读出**（上游加列不用改代码）；
- 命中已有周期 → 覆盖；未命中 → 追加连续 4 行；
- 零值留空（不写 0 污染视图）。
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from exceptions import SummaryStructureError
from models import PeriodKey, RoleSummary, SummaryPlan
from services.summary_service import build_column_plan

# 线上真实表头（14 列，含 2026-10-16 新增的“产品相关”）
HEADER: list[str] = [
    "年份",
    "月份",
    "周期",
    "人员类型",
    "产品相关",
    "沟通协作",
    "流程执行",
    "HS编码",
    "采购/下单",
    "设计相关",
    "资料/文档",
    "其他",
    "合计",
    "问题明细",
]


def period() -> PeriodKey:
    return PeriodKey(
        year=2026,
        month=10,
        week_no=1,
        start=dt.date(2026, 10, 5),
        end=dt.date(2026, 10, 11),
    )


def test_build_column_plan_from_real_header() -> None:
    plan = build_column_plan(HEADER)
    assert plan.prefix_cols == (0, 1, 2, 3)
    assert plan.total_col == 12
    assert plan.detail_col == 13
    assert list(plan.module_cols) == HEADER[4:12]  # 8 个模块列，顺序即表头顺序
    assert plan.module_cols["产品相关"] == 4


def test_build_column_plan_accepts_inserted_column() -> None:
    """上游在中间插列：列号自动右移，代码无需改。"""
    header = HEADER[:4] + ["新模块"] + HEADER[4:]
    plan = build_column_plan(header)
    assert plan.module_cols["新模块"] == 4
    assert plan.module_cols["产品相关"] == 5
    assert plan.total_col == 13
    assert plan.detail_col == 14


def test_build_column_plan_detects_missing_column() -> None:
    with pytest.raises(SummaryStructureError):
        build_column_plan(["年份", "月份", "周期", "人员类型", "沟通协作"])


def test_role_summary_row_layout() -> None:
    plan = build_column_plan(HEADER)
    summary = RoleSummary(
        period=period(),
        role="开发",
        counts={"采购/下单": 1},
        details="1. 漏写采购进度表格",
    )
    row: list[Any] = summary.to_row(plan)
    assert row[0] == 2026
    assert row[1] == 10
    assert row[2] == "第一周（5-11）"
    assert row[3] == "开发"
    assert row[8] == 1  # 采购/下单
    assert row[12] == 1  # 合计
    assert row[13] == "1. 漏写采购进度表格"
    assert summary.total == 1


def test_zero_values_stay_blank() -> None:
    plan = build_column_plan(HEADER)
    empty = RoleSummary(period=period(), role="设计")
    row = empty.to_row(plan)
    assert row[4:12] == [None] * 8
    assert row[12] is None  # 合计为 0 → 留空
    assert row[13] is None  # 明细为空 → 留空


def test_summary_plan_range_for_overwrite() -> None:
    plan = build_column_plan(HEADER)
    summaries = [
        RoleSummary(period=period(), role=role) for role in ("开发", "设计", "转正助理", "新人助理")
    ]
    write_plan = SummaryPlan(
        sheet_id="PTLscI", start_row=2, summaries=summaries, overwriting=True
    )
    assert write_plan.a1_range(plan) == "PTLscI!A2:N5"  # 覆盖已有 4 行
    assert len(write_plan.values(plan)) == 4


def test_summary_plan_range_for_append() -> None:
    plan = build_column_plan(HEADER)
    write_plan = SummaryPlan(
        sheet_id="PTLscI", start_row=6, summaries=[RoleSummary(period=period(), role="开发")]
    )
    assert write_plan.a1_range(plan) == "PTLscI!A6:N6"  # 追加单行也正确
