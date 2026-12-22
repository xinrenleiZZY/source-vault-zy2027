"""周期换算测试（脱网）。

覆盖口径：**取值窗口 = 周一~周日**（WEEK_SPAN_DAYS）+
归属月（按周一~周六多数天 / 平手归上月，MONTH_OWNER_SPAN）+
月内**连续编号不跳号** + 跳月文本展开。

⚠️ 两个跨度是故意分开的：判定用 6 天、展示用 7 天，所以改成整周后**周序号不变**，
汇总表里已有的行仍能被覆盖（只是区间文本从 `5-10` 变 `5-11`）。
"""

from __future__ import annotations

import datetime as dt

import pytest
from services.period import (
    last_week_range,
    month_anchor,
    owner_month,
    period_of,
    week_no_from_text,
    week_range,
)

# (周一, 归属年, 归属月, 周序号, 单元格文本)
PERIOD_CASES = [
    (dt.date(2026, 10, 5), 2026, 10, 1, "第一周（5-11）"),
    (dt.date(2026, 10, 12), 2026, 10, 2, "第二周（12-18）"),
    (dt.date(2026, 9, 21), 2026, 9, 4, "第四周（21-27）"),  # 与人工复盘表“26年9月第4周”一致
    (dt.date(2026, 9, 28), 2026, 9, 5, "第五周（9/28-10/4）"),  # 3:3 平手 → 归上月
    (dt.date(2026, 8, 3), 2026, 8, 1, "第一周（3-9）"),  # 1 日是周六 → 8 月仍从第一周起算
    (dt.date(2026, 7, 27), 2026, 7, 5, "第五周（7/27-8/2）"),  # 1 日是周六 → 归上月
    (dt.date(2026, 11, 2), 2026, 11, 1, "第一周（2-8）"),
    (dt.date(2026, 11, 30), 2026, 12, 1, "第一周（11/30-12/6）"),  # 跳月
    (dt.date(2027, 11, 1), 2027, 11, 1, "第一周（1-7）"),  # 1 日是周一
]


@pytest.mark.parametrize("monday, year, month, week_no, text", PERIOD_CASES)
def test_period_of(monday: dt.date, year: int, month: int, week_no: int, text: str) -> None:
    period = period_of(monday)
    assert (period.year, period.month, period.week_no) == (year, month, week_no)
    assert period.text() == text
    assert period.match_key == (year, month, week_no)


@pytest.mark.parametrize("monday, year, month, week_no, text", PERIOD_CASES)
def test_period_range_is_monday_to_sunday(
    monday: dt.date, year: int, month: int, week_no: int, text: str
) -> None:
    """取值窗口现在是**整周**（含周日），所以调休上班的周日记录也能进汇总。"""
    period = period_of(monday)
    assert period.start == monday
    assert period.end.weekday() == 6  # 周日
    assert (period.end - period.start).days == 6


def test_owner_month_span_is_still_monday_to_saturday() -> None:
    """归属月判定**没动**（仍按周一~周六 6 天）——动了会让周序号整段位移。"""
    assert owner_month(dt.date(2026, 9, 28)) == (2026, 9)  # 3 天 9 月 + 3 天 10 月 → 归上月
    assert owner_month(dt.date(2026, 10, 5)) == (2026, 10)
    assert owner_month(dt.date(2026, 7, 27)) == (2026, 7)


def test_week_and_last_week_range() -> None:
    assert week_range(dt.date(2026, 10, 10)) == (dt.date(2026, 10, 5), dt.date(2026, 10, 11))
    assert last_week_range(dt.date(2026, 10, 12)) == (
        dt.date(2026, 10, 5),
        dt.date(2026, 10, 11),
    )
    # 10/18 是周日，按“周一起算”它属于 10/12~10/18 那一周 → 上一周是 10/05~10/11
    assert last_week_range(dt.date(2026, 10, 18)) == (
        dt.date(2026, 10, 5),
        dt.date(2026, 10, 11),
    )
    assert last_week_range(dt.date(2026, 10, 19)) == (
        dt.date(2026, 10, 12),
        dt.date(2026, 10, 18),
    )


def test_month_anchor() -> None:
    assert month_anchor(2026, 10) == dt.date(2026, 9, 28)
    assert month_anchor(2026, 9) == dt.date(2026, 8, 31)
    assert month_anchor(2027, 11) == dt.date(2027, 11, 1)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("第一周（5-10）", 1),
        ("第二周（12-17）", 2),
        ("第七周", 7),
        ("第十周", 10),
        ("第十二周", 12),
        ("第2周", 2),
        ("第 三 周", 3),
        ("乱写", None),
        ("", None),
    ],
)
def test_week_no_from_text(text: str, expected: int | None) -> None:
    assert week_no_from_text(text) == expected
