"""填写判定测试（脱网）。

优先级铁律：`BAD_DATE` > `INCOMPLETE` > `NOT_RECORDED`，且**一人只报一条**。
"""

from __future__ import annotations

import datetime as dt

import pytest
from models import NONE_TEXT, DailyRecord, IssueKind, ModuleType, RoleType, YesNo
from services.check_rules import find_issue

TODAY = dt.date(2026, 10, 16)


def record(
    row_no: int = 2,
    raw_day: str = "2026-10-16",
    day: dt.date | None = TODAY,
    person: str = "张三",
    role: str = RoleType.DEV.value,
    module: str = ModuleType.OTHER.value,
    brief: str = "有点问题",
    need_weekly: str = YesNo.YES.value,
) -> DailyRecord:
    """构造一条源表记录（默认是一条完整记录）。"""
    return DailyRecord(
        row_no=row_no,
        raw_day=raw_day,
        day=day,
        person=person,
        role=role,
        module=module,
        brief=brief,
        need_weekly=need_weekly,
    )


def test_complete_record_has_no_issue() -> None:
    assert find_issue("张三", [record()], record()) is None


def test_brief_none_exempts_module_and_flag() -> None:
    """`简述=无` 时，问题模块与是否需周汇总可为空。"""
    item = record(module="", brief=NONE_TEXT, need_weekly="")
    assert item.missing_fields() == []
    assert find_issue("张三", [item], item) is None


def test_blank_brief_still_requires_everything() -> None:
    item = record(module="", brief="", need_weekly="")
    assert item.missing_fields() == ["问题模块", "当天问题简述", "是否需周汇总"]


def test_incomplete_reports_missing_fields() -> None:
    item = record(module="", need_weekly="")
    issue = find_issue("张三", [item], item)
    assert issue is not None
    assert issue.kind is IssueKind.INCOMPLETE
    assert issue.missing == ("问题模块", "是否需周汇总")


def test_bad_date_beats_incomplete() -> None:
    """最后一行日期写错时，只报日期问题，不再叠加未填全。"""
    broken = record(row_no=9, raw_day="10/16", day=None)
    issue = find_issue("张三", [], broken)
    assert issue is not None
    assert issue.kind is IssueKind.BAD_DATE
    assert issue.raw_day == "10/16"
    assert issue.missing == ()


def test_bad_date_only_looks_at_last_row() -> None:
    """历史行的坏日期不该影响今天的判定（只看最后一行）。"""
    old_broken = record(row_no=5, raw_day="", day=None)
    today_ok = record(row_no=6)
    assert find_issue("张三", [today_ok], today_ok) is None
    assert old_broken.has_bad_day is False  # 空原文不算“写了但认不出”


def test_not_recorded() -> None:
    issue = find_issue("张三", [], record(row_no=3, day=dt.date(2026, 10, 15)))
    assert issue is not None
    assert issue.kind is IssueKind.NOT_RECORDED
    assert issue.bracket_text() == ""


def test_same_day_multiple_records_one_complete_is_enough() -> None:
    broken = record(row_no=7, module="")
    good = record(row_no=8)
    assert find_issue("张三", [broken, good], good) is None


def test_incomplete_uses_first_record_fields() -> None:
    first = record(row_no=7, module="")
    second = record(row_no=8, need_weekly="")
    issue = find_issue("张三", [first, second], second)
    assert issue is not None
    assert issue.missing == ("问题模块",)


@pytest.mark.parametrize(
    "kind, expected",
    [
        (IssueKind.BAD_DATE, "王五日期无法识别"),
        (IssueKind.INCOMPLETE, "王五缺少：问题模块"),
        (IssueKind.NOT_RECORDED, ""),
    ],
)
def test_bracket_text(kind: IssueKind, expected: str) -> None:
    """`00:00` 文案括号内的那段。"""
    from models import FillIssue

    missing = ("问题模块",) if kind is IssueKind.INCOMPLETE else ()
    issue = FillIssue(name="王五", kind=kind, missing=missing)
    assert issue.bracket_text() == expected
