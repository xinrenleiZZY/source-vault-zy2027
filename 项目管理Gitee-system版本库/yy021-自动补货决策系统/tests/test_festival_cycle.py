from __future__ import annotations

import asyncio
import io
import json
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from openpyxl import Workbook

from app.api.v1.festival_calendar import TEMPLATE_HEADERS, _read_series_key_workbook
from app.services import festival_import as fi
from app.services import festival_lifecycle as fl
from app.services import time_axis as ta
from app.services.festival_calendar_years import sync_festival_year_window
from app.services.festival_year_roll import roll_festival_years


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


class _Session:
    def __init__(self, records=None):
        self.records = records or []
        self.added = []
        self.deleted = []
        self.committed = False

    async def execute(self, *args, **kwargs):
        return _Result(self.records)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.committed = True

    async def delete(self, value):
        self.deleted.append(value)


def _record(
    *,
    date_value: date,
    end_value: date,
    periods: str | None,
    festival: str = "普通节日",
):
    return SimpleNamespace(
        id=1,
        festival=festival,
        festival_kind=None,
        listing_start=None,
        festival_date=datetime.combine(date_value, datetime.min.time()),
        festival_end=datetime.combine(end_value, datetime.min.time()),
        festival_periods=periods,
        launch_stage="12月",
        growth_stage="1月",
        hot_period="2月上旬-中旬",
        mature_stage="2月下旬",
        decline_stage="3月上旬",
        hot_start_month=None,
        hot_end_month=None,
    )


def _year_record(
    *,
    year: int,
    series_key: str = "series-1",
    is_manual: bool = False,
    date_value: date | None = None,
    festival: str = "年度节日",
    record_id: int | None = None,
):
    festival_date = date_value or date(year, 2, 1)
    return SimpleNamespace(
        id=record_id or year,
        series_key=series_key,
        festival_year=year,
        is_manual=is_manual,
        festival=festival,
        festival_en=None,
        festival_kind=None,
        listing_start=datetime.combine(date(year, 1, 1), datetime.min.time()),
        festival_date=datetime.combine(festival_date, datetime.min.time()),
        festival_end=datetime.combine(date(year, 2, 28), datetime.min.time()),
        festival_periods=f'[{{"start":"{year}-02-01","end":"{year}-02-28","label":"年度节日"}}]',
        launch_stage="1月",
        growth_stage="1月",
        hot_period="2月",
        mature_stage="2月",
        decline_stage="2月",
        hot_start_month=2,
        hot_end_month=2,
        notes=None,
    )


def test_normal_festival_year_roll_shifts_main_dates_and_periods():
    rec = _record(
        date_value=date(2026, 2, 1),
        end_value=date(2026, 2, 28),
        periods='[{"start":"2026-02-01","end":"2026-02-28","label":"普通节日"}]',
    )
    session = _Session([rec])

    result = asyncio.run(roll_festival_years(session, 1))

    assert rec.festival_date.date() == date(2027, 2, 1)
    assert rec.festival_end.date() == date(2027, 2, 28)
    periods = json.loads(rec.festival_periods)
    assert periods == [{"start": "2027-02-01", "end": "2027-02-28", "label": "普通节日"}]
    assert result["period_rows"] == 1
    assert result["period_errors"] == []


def test_cross_year_period_keeps_cross_year_shape_after_roll():
    rec = _record(
        date_value=date(2027, 1, 1),
        end_value=date(2027, 1, 1),
        periods='[{"start":"2026-12-31","end":"2027-01-01","label":"跨年"}]',
        festival="跨年",
    )

    asyncio.run(roll_festival_years(_Session([rec]), 1))

    periods = json.loads(rec.festival_periods)
    assert periods == [{"start": "2027-12-31", "end": "2028-01-01", "label": "跨年"}]


def test_three_year_window_fills_missing_years():
    center = _year_record(year=2026)
    session = _Session([center])

    result = asyncio.run(sync_festival_year_window(session, 2026))

    assert result["rows_created"] == 2
    assert len(session.added) == 2
    assert {row.festival_year for row in session.added} == {2025, 2027}
    assert all(row.festival_year == 2027 or row.festival_date.year == 2025 for row in session.added)


def test_manual_future_year_is_never_overwritten():
    center = _year_record(year=2026)
    manual_future = _year_record(
        year=2027,
        is_manual=True,
        date_value=date(2032, 5, 20),
    )
    session = _Session([center, manual_future])

    result = asyncio.run(
        sync_festival_year_window(session, 2026, update_auto=True)
    )

    assert manual_future.festival_date.date() == date(2032, 5, 20)
    assert result["manual_rows_preserved"] == 1
    assert {row.festival_year for row in session.added} == {2025}


def test_auto_future_year_is_recalculated_from_manual_current_year():
    center = _year_record(year=2026, is_manual=True, date_value=date(2026, 3, 10))
    auto_future = _year_record(year=2027, is_manual=False, date_value=date(2031, 8, 1))
    session = _Session([center, auto_future])

    result = asyncio.run(
        sync_festival_year_window(session, 2026, update_auto=True)
    )

    assert auto_future.festival_date.date() == date(2027, 3, 10)
    assert result["rows_updated"] == 1


def test_empty_series_key_requires_confirmation_and_creates_new_series():
    first = _year_record(
        year=2026,
        series_key="christian-1",
        festival="Christian基督教主题",
        record_id=101,
    )
    second = _year_record(
        year=2026,
        series_key="christian-2",
        festival="Christian基督教主题",
        record_id=102,
    )
    session = _Session([first, second])
    row1 = (
        "Christian基督教主题", "2026-02-01", "2026-03-29", "2026-04-20",
        "1月", "2月", "3月", "4月上旬", "4月中旬", "导入第一段",
    )
    row2 = (
        "Christian基督教主题", "2026-09-01", "2026-10-01", "2026-11-30",
        "9月", "10月", "11月上旬-中旬", "11月中旬", "11月下旬", "导入第二段",
    )

    try:
        asyncio.run(
            fi.import_festival_rows(session, [row1, row2], use_ai=False, festival_year=2026)
        )
    except fi.EmptySeriesKeyConfirmationRequired as exc:
        assert "series_key 为空" in str(exc)
    else:
        raise AssertionError("空 series_key 未触发确认")

    result = asyncio.run(
        fi.import_festival_rows(
            session,
            [row1, row2],
            use_ai=False,
            festival_year=2026,
            confirm_empty_series_key=True,
        )
    )

    assert result["updated"] == 0
    assert result["added"] == 2
    assert first.series_key == "christian-1"
    assert second.series_key == "christian-2"
    assert len(session.added) == 2
    assert {row.series_key for row in session.added} != {"christian-1", "christian-2"}


def test_import_validation_reports_empty_duplicate_and_name_conflict():
    existing = _year_record(
        year=2026,
        series_key="series-a",
        festival="原节日",
    )
    session = _Session([existing])
    rows = [
        ("空键节日", "2026-01-01", "2026-02-01", "2026-02-10", "1月", "2月", "2月", "2月", "2月", None, ""),
        ("名字不同", "2026-01-01", "2026-02-01", "2026-02-10", "1月", "2月", "2月", "2月", "2月", None, "series-a"),
        ("重复节日", "2026-01-01", "2026-02-01", "2026-02-10", "1月", "2月", "2月", "2月", "2月", None, "series-b"),
        ("重复节日二", "2026-01-01", "2026-02-01", "2026-02-10", "1月", "2月", "2月", "2月", "2月", None, "series-b"),
    ]

    result = asyncio.run(fi.validate_import_rows(session, rows, 2026))

    assert result["can_import"] is False
    assert result["requires_confirmation"] is True
    assert result["empty_series_keys"][0]["festival"] == "空键节日"
    assert result["duplicate_series_keys"][0]["series_key"] == "series-b"
    assert result["name_conflicts"][0]["imported_festival"] == "名字不同"
    assert any("series_key 为空" in item for item in result["warnings"])
    assert any("重复" in item for item in result["errors"])


def test_old_excel_without_series_key_is_rejected():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(TEMPLATE_HEADERS[:-1])
    sheet.append(["万圣节", "2026-07-25", "2026-10-31", "2026-10-31", "7月", "8月", "9月", "10月", "10月", None])
    buffer = io.BytesIO()
    workbook.save(buffer)

    with pytest.raises(HTTPException) as exc:
        _read_series_key_workbook(buffer.getvalue())

    assert exc.value.status_code == 400
    assert "不兼容旧 Excel" in str(exc.value.detail)


def test_new_excel_with_series_key_column_is_normalized():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(TEMPLATE_HEADERS)
    sheet.append(["万圣节", "2026-07-25", "2026-10-31", "2026-10-31", "7月", "8月", "9月", "10月", "10月", None, "halloween-series"])
    buffer = io.BytesIO()
    workbook.save(buffer)

    rows = _read_series_key_workbook(buffer.getvalue())

    assert len(rows) == 1
    assert len(rows[0]) == 11
    assert rows[0][10] == "halloween-series"


def test_import_series_key_name_mismatch_requires_confirmation_then_renames_all_years():
    previous = _year_record(
        year=2025,
        series_key="stable-series",
        festival="旧节日名",
        record_id=201,
    )
    current = _year_record(
        year=2026,
        series_key="stable-series",
        festival="旧节日名",
        record_id=202,
    )
    session = _Session([previous, current])
    row = (
        "新节日名", "2026-02-01", "2026-03-01", "2026-03-10",
        "1月", "2月", "3月", "3月", "3月", "改名导入", "stable-series",
    )

    try:
        asyncio.run(
            fi.import_festival_rows(session, [row], use_ai=False, festival_year=2026)
        )
    except fi.FestivalSeriesNameConflict as exc:
        assert "SERIES_KEY_NAME_CONFLICT" in str(exc)
        assert "旧节日名" in str(exc)
        assert "新节日名" in str(exc)
    else:
        raise AssertionError("series_key 名称冲突未触发")

    assert session.committed is False
    assert previous.festival == "旧节日名"
    assert current.festival == "旧节日名"

    result = asyncio.run(
        fi.import_festival_rows(
            session,
            [row],
            use_ai=False,
            festival_year=2026,
            confirm_series_rename=True,
        )
    )

    assert result["updated"] == 1
    assert result["renamed"] == 2
    assert previous.festival == "新节日名"
    assert current.festival == "新节日名"
    assert previous.is_manual is True
    assert current.is_manual is True


def test_write_synchronization_aligns_period_years():
    rec = _record(
        date_value=date(2027, 2, 1),
        end_value=date(2027, 2, 28),
        periods='[{"start":"2026-02-01","end":"2026-02-28","label":"黑人历史月"}]',
        festival="黑人历史月",
    )

    changed = fl.synchronize_festival_periods(rec)

    assert changed is True
    periods = json.loads(rec.festival_periods)
    assert periods == [{"start": "2027-02-01", "end": "2027-02-28", "label": "黑人历史月"}]


def test_import_2027_festival_does_not_generate_2026_period(monkeypatch):
    async def fake_ai(_text, _festival, _field, year):
        return [{"start": f"{year}-02-01", "end": f"{year}-02-28", "label": "黑人历史月"}]

    monkeypatch.setattr(fi, "ai_extract_periods", fake_ai)
    row = (
        "黑人历史月",
        "2026-12-01",
        "2月（黑人历史月）",
        "2027-02-28",
        "12月",
        "1月",
        "2月上旬-中旬",
        "2月下旬",
        "3月上旬",
        None,
        "black-history-series",
    )
    session = _Session()

    result = asyncio.run(
        fi.import_festival_rows(session, [row], use_ai=True, festival_year=2027)
    )

    assert result["imported"] == 1
    assert session.committed is True
    periods = json.loads(session.added[0].festival_periods)
    assert periods[0]["start"] == "2027-02-01"
    assert periods[0]["end"] == "2027-02-28"


def test_lifecycle_and_time_axis_use_same_2027_cycle_for_black_history(monkeypatch):
    stale = '[{"start":"2026-02-01","end":"2026-02-28","label":"黑人历史月"}]'
    rec = _record(
        date_value=date(2027, 2, 1),
        end_value=date(2027, 2, 28),
        periods=stale,
        festival="黑人历史月",
    )
    product = SimpleNamespace(
        asin="B0DQ815BYW",
        festival="黑人历史月",
        product_type="节日产品",
        product_stage="老品",
        product_level="D",
        category="纸质挂饰类",
        lead_time=None,
    )
    session = _Session([rec])

    async def fake_match(_festival, _session):
        return "黑人历史月"

    class FakeDate(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 1)

    monkeypatch.setattr(fl, "match_festival_name", fake_match)
    monkeypatch.setattr(ta, "date", FakeDate)

    lifecycle = asyncio.run(
        fl.lifecycle_by_festival(product, session, current_date=date(2026, 12, 1))
    )
    info = asyncio.run(ta.get_festival_info("黑人历史月", session))
    phase = asyncio.run(ta.get_sales_phase(product, session))

    assert lifecycle == "启动期"
    assert info["cycle_anchor"] == date(2027, 2, 1)
    assert info["period_years_adjusted"] is True
    assert info["festival_periods"][0]["start"] == date(2027, 2, 1)
    assert info["festival_periods"][0]["end"] == date(2027, 2, 28)
    assert phase["days_to_festival"] == 62
    assert phase["phase"] == ta.PHASE_PREP
    assert phase["is_in_season"] is True


def test_invalid_festival_periods_are_reported_instead_of_silently_banned():
    rec = _record(
        date_value=date(2027, 2, 1),
        end_value=date(2027, 2, 28),
        periods="{not-json}",
        festival="黑人历史月",
    )

    cycle = fl.resolve_festival_cycle(rec)

    assert cycle.periods == ()
    assert cycle.issues
    assert "festival_periods" in cycle.issues[0]
