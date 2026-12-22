from datetime import date

from scripts.sync_profit_report import _build_payload, _extract, _window_start


def test_profit_window_uses_rolling_30_days():
    assert _window_start(date(2026, 10, 20), 30) == date(2026, 9, 20)


def test_profit_payload_uses_range_not_single_day():
    payload = _build_payload("2026-09-20", "2026-10-20", 0, 100, 1)

    assert payload["startDate"] == "2026-09-20"
    assert payload["endDate"] == "2026-10-20"


def test_profit_extract_keeps_window_metadata():
    rec = _extract(
        {
            "asins": "B0CCNRZKYZ",
            "grossRate": "-0.2187",
            "grossProfit": "-709.26",
            "totalSalesQuantity": "227",
        },
        "2026-09-20",
        "2026-10-20",
    )

    assert rec["asin"] == "B0CCNRZKYZ"
    assert rec["gross_rate"] == -0.2187
    assert rec["gross_profit"] == -709.26
    assert rec["sales_quantity"] == 227
    assert '"_window_start": "2026-09-20"' in rec["raw_data"]
    assert '"_window_end": "2026-10-20"' in rec["raw_data"]
