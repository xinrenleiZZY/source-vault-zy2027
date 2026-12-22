"""日期解析测试（脱网）。

源表 A 列是人工填的，写法很杂；这里把实测见过的写法与"必须拒绝"的写法都钉住。
"""

from __future__ import annotations

import datetime as dt

import pytest
from utils import date_range_text, parse_day, week_monday

OK_CASES = [
    ("2026-10-13", dt.date(2026, 10, 13)),
    ("2026/10/12", dt.date(2026, 10, 12)),
    ("2026/10/7", dt.date(2026, 10, 7)),
    ("2026/1/1", dt.date(2026, 1, 1)),
    ("2026-1-1", dt.date(2026, 1, 1)),
    ("2026.1.1", dt.date(2026, 1, 1)),
    ("2026/01/1", dt.date(2026, 1, 1)),
    ("2026年1月1日", dt.date(2026, 1, 1)),
    ("2026/01/01 08:30", dt.date(2026, 1, 1)),
    ("2026-1-1 0:00", dt.date(2026, 1, 1)),
    ("20260101", dt.date(2026, 1, 1)),
    ("2026/10/13 12:34:56", dt.date(2026, 10, 13)),
    ("  2026-10-13  ", dt.date(2026, 10, 13)),
    (dt.date(2026, 10, 13), dt.date(2026, 10, 13)),
    (dt.datetime(2026, 10, 13, 9, 30), dt.date(2026, 10, 13)),
    (46288.666, dt.date(2026, 9, 23)),  # Excel 序列号兜底
]

BAD_CASES = [
    None,
    "",
    "   ",
    "10/16",  # 缺年份 → 应触发“日期无法识别”提醒
    "2026/13/1",  # 非法月
    "2026/2/30",  # 非法日
    "abc",
    "2026年",
    "1234567890123",  # 数字但不在序列号区间
]


@pytest.mark.parametrize("value, expected", OK_CASES)
def test_parse_day_ok(value: object, expected: dt.date) -> None:
    assert parse_day(value) == expected


@pytest.mark.parametrize("value", BAD_CASES)
def test_parse_day_rejects(value: object) -> None:
    assert parse_day(value) is None


def test_week_monday_and_range_text() -> None:
    assert week_monday(dt.date(2026, 10, 10)) == dt.date(2026, 10, 5)  # 周六 → 本周一
    assert date_range_text(dt.date(2026, 10, 5), dt.date(2026, 10, 10)) == "5-10"
    assert date_range_text(dt.date(2026, 11, 30), dt.date(2026, 12, 5)) == "11/30-12/5"
