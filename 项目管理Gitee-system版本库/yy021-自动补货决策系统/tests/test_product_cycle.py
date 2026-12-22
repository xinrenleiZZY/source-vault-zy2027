from __future__ import annotations

import asyncio
from datetime import date
from types import SimpleNamespace

from app.services.product_cycle import (
    FestivalCalendarResolutionError,
    MultiFestivalPeriodOverlapError,
    ProductCycleContext,
    resolve_product_cycle_context,
)
from app.services import product_cycle as product_cycle_module
from app.services.tag_festival import classify_product_result


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class _SequenceSession:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.index = 0

    async def execute(self, *_args, **_kwargs):
        rows = self.answers[self.index]
        self.index += 1
        return _Result(rows)


def _calendar(
    festival: str,
    launch_stage: str,
    *,
    year: int = 2026,
):
    return SimpleNamespace(
        festival=festival,
        festival_year=year,
        festival_date=None,
        festival_end=None,
        launch_stage=launch_stage,
        growth_stage=None,
        hot_period=None,
        mature_stage=None,
        decline_stage=None,
    )


def _candidate(festival: str, priority: int):
    return SimpleNamespace(
        festival=festival,
        source_tags=[festival],
        priority=priority,
        id=priority,
    )


def _product(product_type: str):
    return SimpleNamespace(
        asin="B0TESTCYCLE",
        product_type=product_type,
        festival=None,
        active_festival=None,
        analysis_mode=None,
        cycle_resolution_status=None,
        cycle_resolved_at=None,
        cycle_resolution_error=None,
        classification_error="存在多个节日候选但没有长期产品标签",
        life_cycle=None,
    )


def test_classification_builds_all_candidates_and_long_flag():
    result = classify_product_result(
        '["节日A", "节日B", "长期"]',
        long_tags="长期",
        festival_map={"节日A": "节日A", "节日B": "节日B"},
    )

    assert result.festivals == ["节日A", "节日B"]
    assert result.long_term is True
    assert result.product_type == "多节日+长期产品"
    assert result.error is None


def test_multiple_festivals_without_long_is_classification_error():
    result = classify_product_result(
        '["节日A", "节日B"]',
        long_tags="长期",
        festival_map={"节日A": "节日A", "节日B": "节日B"},
    )

    assert result.festivals == ["节日A", "节日B"]
    assert result.product_type == "多节日分类异常"
    assert "没有长期产品标签" in result.error


def test_duplicate_tags_mapping_same_festival_are_deduplicated():
    result = classify_product_result(
        '["节日A", "节日A别名", "长期"]',
        long_tags="长期",
        festival_map={"节日A": "节日A", "节日A别名": "节日A"},
    )

    assert result.festivals == ["节日A"]
    assert result.product_type == "单节日+长期产品"
    assert result.source_tags["节日A"] == ["节日A", "节日A别名"]


def test_unknown_tag_without_long_is_unclassified():
    result = classify_product_result(
        '["未知主题"]',
        long_tags="长期",
        festival_map={"节日A": "节日A"},
    )

    assert result.festivals == []
    assert result.product_type == "未分类"


def test_multi_festival_selects_only_current_period():
    product = _product("多节日+长期产品")
    session = _SequenceSession(
        [_candidate("节日A", 0), _candidate("节日B", 1)],
        [_calendar("节日A", "3月"), _calendar("节日B", "4月")],
    )

    context = asyncio.run(
        resolve_product_cycle_context(
            session,
            product,
            date(2026, 3, 15),
            persist=False,
        )
    )

    assert context.analysis_mode == "festival"
    assert context.active_festival == "节日A"
    assert context.life_cycle == "启动期"
    assert context.cycle_status == "normal"


def test_multi_festival_outside_all_periods_uses_long_term():
    product = _product("多节日+长期产品")
    session = _SequenceSession(
        [_candidate("节日A", 0), _candidate("节日B", 1)],
        [_calendar("节日A", "3月"), _calendar("节日B", "4月")],
    )

    context = asyncio.run(
        resolve_product_cycle_context(
            session,
            product,
            date(2026, 6, 15),
            persist=False,
        )
    )

    assert context.analysis_mode == "long_term"
    assert context.active_festival is None
    assert context.life_cycle == "热卖期"
    assert context.cycle_status == "outside_all_festivals"


def test_multi_festival_overlap_is_blocked():
    product = _product("多节日+长期产品")
    session = _SequenceSession(
        [_candidate("节日A", 0), _candidate("节日B", 1)],
        [_calendar("节日A", "3月"), _calendar("节日B", "3月")],
    )

    context = asyncio.run(
        resolve_product_cycle_context(
            session,
            product,
            date(2026, 3, 15),
            persist=False,
        )
    )

    assert context.analysis_mode == "invalid"
    assert context.cycle_status == "overlap"
    try:
        context.raise_if_invalid()
    except MultiFestivalPeriodOverlapError:
        pass
    else:
        raise AssertionError("周期重叠未阻止分析")


def test_multi_festival_without_long_uses_highest_previous_cycle_sales(monkeypatch):
    product = _product("多节日分类异常")
    session = _SequenceSession(
        [_candidate("节日A", 0), _candidate("节日B", 1)],
        [_calendar("节日A", "3月"), _calendar("节日B", "3月")],
    )

    async def fake_sales(_session, _asin, record, _today):
        return 5 if record.festival == "节日A" else 10

    monkeypatch.setattr(product_cycle_module, "_previous_cycle_sales", fake_sales)

    context = asyncio.run(
        resolve_product_cycle_context(
            session,
            product,
            date(2026, 3, 15),
            persist=False,
        )
    )

    assert context.analysis_mode == "festival"
    assert context.active_festival == "节日B"
    assert context.cycle_status == "normal"
    assert context.candidates == ["节日B"]


def test_missing_calendar_is_data_error_not_long_term():
    product = _product("多节日+长期产品")
    session = _SequenceSession(
        [_candidate("节日A", 0), _candidate("节日B", 1)],
        [_calendar("节日A", "3月")],
    )

    context = asyncio.run(
        resolve_product_cycle_context(
            session,
            product,
            date(2026, 3, 15),
            persist=False,
        )
    )

    assert context.analysis_mode == "invalid"
    assert context.cycle_status == "calendar_error"
    try:
        context.raise_if_invalid()
    except FestivalCalendarResolutionError:
        pass
    else:
        raise AssertionError("日历缺失未阻止分析")


def test_previous_cycle_sales_uses_full_lifecycle_shifted_one_year(monkeypatch):
    record = SimpleNamespace(
        festival_date=date(2026, 3, 15),
        festival_end=date(2026, 3, 15),
        listing_start=None,
        launch_stage="1月",
        growth_stage="2月",
        hot_period="3月",
        mature_stage="4月",
        decline_stage="5月",
    )
    captured = {}

    async def fake_sum(_asin, start, end, _session):
        captured["start"] = start
        captured["end"] = end
        return 100

    monkeypatch.setattr(product_cycle_module, "sum_daily_sales_dual", fake_sum)

    total = asyncio.run(
        product_cycle_module._previous_cycle_sales(
            object(),
            "B0TESTCYCLE",
            record,
            date(2026, 12, 7),
        )
    )

    assert total == 100
    assert captured["start"] == date(2025, 1, 1)
    assert captured["end"] == date(2025, 5, 31)
