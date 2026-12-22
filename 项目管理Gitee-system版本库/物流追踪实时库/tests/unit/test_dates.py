"""日期解析单元测试：重点覆盖"缺失"与"解析失败"的区分（P0 修复）。"""

from __future__ import annotations

import datetime as dt

import pytest

from app.dates import DateParseError, arrival_date, parse_date, to_iso


@pytest.mark.parametrize(
    ("raw", "anchor", "expected"),
    [
        ("2026-09-13", None, "2026-09-13"),
        ("2026/9/13", None, "2026-09-13"),
        ("2026年9月13日", None, "2026-09-13"),
        ("9/13", dt.date(2026, 9, 8), "2026-09-13"),
        ("9月13日", dt.date(2026, 9, 8), "2026-09-13"),
        ("1/5", dt.date(2026, 12, 30), "2027-01-05"),
        ("1/5", dt.date(2026, 1, 3), "2026-01-05"),
        (dt.date(2026, 9, 13), None, "2026-09-13"),
        (dt.datetime(2026, 9, 13, 8, 30), None, "2026-09-13"),
        (46278, None, "2026-09-13"),
        ("2026-09-13 00:00:00", None, "2026-09-13"),
    ],
)
def test_parse_date_variants(raw: object, anchor: dt.date | None, expected: str) -> None:
    parsed = parse_date(raw, anchor)  # type: ignore[arg-type]
    assert parsed is not None
    assert parsed.isoformat() == expected


@pytest.mark.parametrize("blank", [None, "", "   "])
def test_blank_is_not_error(blank: object) -> None:
    """字段缺失是合法的"本来没数据"，必须返回 None 而不是异常。"""
    assert parse_date(blank) is None  # type: ignore[arg-type]
    assert to_iso(blank) is None  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", ["不是日期", "2026-13-45", "abc/def", True, 99999])
def test_unparseable_raises(bad: object) -> None:
    """字段有值但解析不了必须报错，禁止静默变成空值。"""
    with pytest.raises(DateParseError):
        parse_date(bad)  # type: ignore[arg-type]


def test_arrival_date_offset() -> None:
    assert arrival_date("2026-09-13", 14) == "2026-09-27"
    assert arrival_date("2026-09-13", 0) == "2026-09-13"
    assert arrival_date(None, 14) is None
    assert arrival_date("坏日期", 14) is None
