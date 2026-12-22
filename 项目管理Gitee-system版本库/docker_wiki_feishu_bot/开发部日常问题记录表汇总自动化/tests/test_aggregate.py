"""统计与校验测试（脱网）。

铁律：校验**只跑当次要汇总的记录**（历史脏值不阻断），但一旦命中就带行号报错。
"""

from __future__ import annotations

import datetime as dt

import pytest
from exceptions import DirtyModuleError, UnknownRoleError
from models import DailyRecord, ModuleType, RoleType, YesNo
from services.aggregate import (
    build_details,
    count_by_role,
    last_record_by_person,
    records_of_day,
    unknown_role_items,
    validate_for_summary,
)

MODULES = [m.value for m in ModuleType]
ROLES = [r.value for r in RoleType]


def record(
    row_no: int,
    person: str,
    role: str = RoleType.DEV.value,
    module: str = ModuleType.OTHER.value,
    brief: str = "简述",
    day: dt.date | None = dt.date(2026, 10, 13),
    need_weekly: str = YesNo.YES.value,
) -> DailyRecord:
    return DailyRecord(
        row_no=row_no,
        raw_day="2026-10-13",
        day=day,
        person=person,
        role=role,
        module=module,
        brief=brief,
        need_weekly=need_weekly,
    )


def test_count_by_role_keeps_only_non_zero() -> None:
    records = [
        record(2, "甲", module=ModuleType.PURCHASE.value),
        record(3, "乙", module=ModuleType.PURCHASE.value),
        record(4, "丙", module=ModuleType.OTHER.value),
        record(5, "丁", role=RoleType.DESIGN.value, module=ModuleType.DOCS.value),
    ]
    counts = count_by_role(records, MODULES)
    assert counts["开发"] == {"采购/下单": 2, "其他": 1}
    assert counts["设计"] == {"资料/文档": 1}
    assert "转正助理" not in counts  # 没数据的人不出现


def test_build_details_dedupes_and_numbers_in_row_order() -> None:
    records = [
        record(2, "甲", brief="第一条"),
        record(3, "甲", brief="第一条"),  # 重复 → 去掉
        record(4, "甲", brief="第二条\n带换行"),  # 内部换行压成空格
        record(5, "甲", brief="无"),  # “无”不算明细
        record(6, "甲", brief="   "),  # 空白不算
    ]
    assert build_details(records) == "1. 第一条\n2. 第二条 带换行"


def test_validate_accepts_clean_records() -> None:
    validate_for_summary([record(2, "甲")], MODULES, ROLES)


def test_validate_reports_dirty_module_with_row_no() -> None:
    with pytest.raises(DirtyModuleError) as exc:
        validate_for_summary(
            [record(2, "甲"), record(210, "许雪玲", role=RoleType.PROBATION_ASSISTANT.value, module="检查ai")],
            MODULES,
            ROLES,
        )
    assert exc.value.items == [(210, "许雪玲", "检查ai")]
    assert "第 210 行" in str(exc.value)


def test_validate_reports_blank_module() -> None:
    """模块为空也要拦（否则无法归类）。"""
    with pytest.raises(DirtyModuleError) as exc:
        validate_for_summary([record(20, "甲", module="")], MODULES, ROLES)
    assert exc.value.items == [(20, "甲", "（空）")]


def test_validate_reports_unknown_role() -> None:
    with pytest.raises(UnknownRoleError) as exc:
        validate_for_summary([record(7, "甲", role="实习生")], MODULES, ROLES)
    assert exc.value.items == [(7, "甲", "实习生")]


def test_unknown_role_items_is_warning_only() -> None:
    items = unknown_role_items([record(7, "甲", role="实习生"), record(8, "乙")], ROLES)
    assert items == [(7, "甲", "实习生")]


def test_last_record_by_person_follows_row_order() -> None:
    records = [
        record(2, "甲", brief="旧"),
        record(9, "乙", brief="乙的"),
        record(11, "甲", brief="新"),
    ]
    latest = last_record_by_person(records)
    assert latest["甲"].row_no == 11
    assert latest["甲"].brief == "新"
    assert latest["乙"].row_no == 9


def test_records_of_day_filters_by_date() -> None:
    records = [
        record(2, "甲", day=dt.date(2026, 10, 13)),
        record(3, "甲", day=dt.date(2026, 10, 14)),
        record(4, "甲", day=None),
    ]
    assert [r.row_no for r in records_of_day(records, dt.date(2026, 10, 13))] == [2]
    assert records_of_day(records, dt.date(2026, 10, 15)) == []
