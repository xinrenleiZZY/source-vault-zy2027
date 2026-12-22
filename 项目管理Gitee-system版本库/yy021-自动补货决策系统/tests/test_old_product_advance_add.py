from datetime import date
from types import SimpleNamespace

import pytest

import app.services.old_product_advance_add as advance_service
from app.services.old_product_advance_add import (
    TITLE_BLOCKED,
    TITLE_DATA_MISSING,
    TITLE_OBSERVE,
    TITLE_PURCHASE,
    advance_add_cycle_window,
    calculate_add_quantities,
    choose_listing_cycle,
    classify_profit_rate,
    festival_year_candidates,
    normalize_exclusion_asin,
    previous_advance_add_cycle_window,
    previous_festival_record,
)
from app.services.festival_lifecycle import (
    lifecycle_window_for_record,
    previous_lifecycle_window,
)


def test_profit_rate_boundaries_are_exact():
    assert classify_profit_rate(None) == ("data_missing", TITLE_DATA_MISSING, True)
    assert classify_profit_rate(-0.0001) == ("blocked", TITLE_BLOCKED, True)
    assert classify_profit_rate(0) == ("observe", TITLE_OBSERVE, True)
    assert classify_profit_rate(0.15) == ("observe", TITLE_OBSERVE, True)
    assert classify_profit_rate(0.150001) == ("purchase", TITLE_PURCHASE, True)


def test_exclusion_asin_is_trimmed_and_uppercased():
    assert normalize_exclusion_asin(" b0bpt2bv66 ") == "B0BPT2BV66"


def test_exclusion_asin_rejects_invalid_value():
    with pytest.raises(ValueError, match="ASIN 格式不正确"):
        normalize_exclusion_asin("invalid")


def test_advance_add_cycle_requires_previous_calendar_record():
    record = SimpleNamespace(
        listing_start=date(2026, 12, 25),
        festival_end=date(2027, 3, 28),
    )
    assert advance_add_cycle_window(record) == (
        date(2026, 12, 25),
        date(2027, 3, 28),
    )
    assert previous_advance_add_cycle_window(record) is None


def test_previous_advance_add_cycle_uses_previous_calendar_record():
    current = SimpleNamespace(
        id=3,
        series_key="easter",
        festival_year=2027,
        festival="复活节",
        listing_start=date(2026, 12, 25),
        festival_end=date(2027, 3, 28),
    )
    previous = SimpleNamespace(
        id=2,
        series_key="easter",
        festival_year=2026,
        festival="复活节",
        listing_start=date(2025, 12, 25),
        festival_end=date(2026, 4, 5),
    )
    assert previous_festival_record(current, [previous, current]) is previous
    assert previous_advance_add_cycle_window(current, previous) == (
        date(2025, 12, 25),
        date(2026, 4, 5),
    )


def test_quantity_rules_round_first_batch_to_box_then_subtract_inventory():
    result = calculate_add_quantities(
        last_year_sales=499,
        box_quantity=60,
        current_inventory=100,
    )
    assert result["base_add_qty"] == 499
    assert result["first_add_qty"] == 540
    assert result["final_add_qty"] == 440
    assert result["box_rounding_applied"] is True


def test_positive_in_transit_marks_first_batch_completed_and_zeros_final_quantity():
    result = calculate_add_quantities(
        last_year_sales=499,
        box_quantity=60,
        current_inventory=100,
        in_transit_total=30,
    )
    assert result["base_add_qty"] == 499
    assert result["first_add_qty"] == 540
    assert result["final_add_qty"] == 0


def test_zero_in_transit_keeps_normal_final_quantity():
    result = calculate_add_quantities(
        last_year_sales=499,
        box_quantity=60,
        current_inventory=100,
        in_transit_total=0,
    )
    assert result["final_add_qty"] == 440


def test_quantity_rules_cap_sales_at_500():
    result = calculate_add_quantities(
        last_year_sales=500,
        box_quantity=60,
        current_inventory=0,
    )
    assert result["base_add_qty"] == 500
    assert result["first_add_qty"] == 540
    assert result["final_add_qty"] == 540


def test_missing_box_only_returns_theoretical_quantity():
    result = calculate_add_quantities(
        last_year_sales=420,
        box_quantity=None,
        current_inventory=50,
    )
    assert result == {
        "base_add_qty": 420,
        "first_add_qty": 420,
        "final_add_qty": None,
        "box_rounding_applied": False,
    }


def test_missing_sales_does_not_generate_quantity():
    result = calculate_add_quantities(
        last_year_sales=None,
        box_quantity=50,
        current_inventory=20,
    )
    assert result["base_add_qty"] is None
    assert result["first_add_qty"] is None
    assert result["final_add_qty"] is None


def test_previous_lifecycle_uses_launch_through_decline_and_crosses_year():
    record = SimpleNamespace(
        listing_start=date(2026, 12, 10),
        festival_date=date(2027, 2, 14),
        launch_stage="12月",
        decline_stage="2月中旬",
    )
    assert lifecycle_window_for_record(record) == (
        date(2026, 12, 1),
        date(2027, 2, 20),
    )
    assert previous_lifecycle_window(record) == (
        date(2025, 12, 1),
        date(2026, 2, 20),
    )


def test_previous_lifecycle_aligns_december_launch_to_january_listing():
    record = SimpleNamespace(
        listing_start=date(2027, 1, 1),
        festival_date=date(2027, 2, 1),
        launch_stage="12月",
        decline_stage="3月上旬",
    )
    assert lifecycle_window_for_record(record) == (
        date(2026, 12, 1),
        date(2027, 3, 10),
    )
    assert previous_lifecycle_window(record) == (
        date(2025, 12, 1),
        date(2026, 3, 10),
    )


@pytest.mark.asyncio
async def test_previous_cycle_metrics_request_exact_start_and_end(monkeypatch):
    called = {}

    def fake_fetch(asin, start_date, end_date):
        called.update(asin=asin, start_date=start_date, end_date=end_date)
        return {"sales_quantity": 73, "gross_rate": 0.2871}

    monkeypatch.setattr(advance_service, "fetch_asin_period_profit", fake_fetch)
    result = await advance_service.load_previous_cycle_metrics(
        "B09PTM1CPZ",
        date(2025, 12, 1),
        date(2026, 2, 20),
    )

    assert result["gross_rate"] == 0.2871
    assert called == {
        "asin": "B09PTM1CPZ",
        "start_date": "2025-12-01",
        "end_date": "2026-02-20",
    }


@pytest.mark.asyncio
async def test_cycle_history_uses_period_metrics_and_official_profit_rate(monkeypatch):
    async def fake_load(_asin, _start_date, _end_date):
        return {
            "sales_quantity": 73,
            "sales_amount": 1115.0,
            "gross_profit": 320.19,
            "gross_rate": 0.2871,
            "ad_spend": 25.0,
        }

    monkeypatch.setattr(advance_service, "load_previous_cycle_metrics", fake_load)
    history = await advance_service._load_cycle_history(
        "B09PTM1CPZ",
        object(),
        date(2025, 12, 1),
        date(2026, 2, 20),
    )

    assert history["last_year_sales"] == 73
    assert history["last_year_profit_rate"] == pytest.approx(0.2871)
    assert history["history_month_keys"] == ["2025-12", "2026-01", "2026-02"]
    assert history["sales_data_present"] is True
    assert history["profit_data_present"] is True


def test_listing_cycle_uses_future_window_and_earliest_date():
    today = date(2026, 11, 26)
    records = [
        SimpleNamespace(listing_start=date(2026, 11, 20), name="past"),
        SimpleNamespace(listing_start=date(2027, 3, 1), name="outside"),
        SimpleNamespace(listing_start=date(2027, 2, 24), name="ninety-days"),
        SimpleNamespace(listing_start=date(2027, 1, 15), name="earlier"),
    ]
    chosen = choose_listing_cycle(records, today)
    assert chosen.name == "earlier"


def test_listing_cycle_scope_includes_next_festival_year():
    assert festival_year_candidates(date(2026, 12, 7)) == (2026, 2027)


def test_listing_date_today_does_not_trigger():
    today = date(2026, 11, 26)
    records = [SimpleNamespace(listing_start=date(2026, 11, 26), name="today")]
    assert choose_listing_cycle(records, today) is None
