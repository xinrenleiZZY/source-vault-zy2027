"""批量毛利汇总测试。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import profit_summary  # noqa: E402


def test_aggregate_totals_and_blended_margin():
    items = [
        {"asin": "A", "gross_profit": 10, "sales_amount": 100, "units": 1},
        {"asin": "B", "gross_profit": 20, "sales_amount": 200, "units": 2},
    ]
    agg = profit_summary.aggregate(items)
    assert agg["gross_profit"] == 30
    assert agg["sales_amount"] == 300
    assert agg["units"] == 3
    assert agg["blended_margin_pct"] == 10.0
    assert agg["asins_with_data"] == 2


def test_same_asin_multiple_months_counts_once():
    items = [
        {"asin": "A", "month": "2026-09", "gross_profit": 10, "sales_amount": 100, "units": 1},
        {"asin": "A", "month": "2026-10", "gross_profit": 20, "sales_amount": 200, "units": 2},
    ]
    agg = profit_summary.aggregate(items)
    assert agg["asins_with_data"] == 1
    assert agg["months"] == ["2026-09", "2026-10"]
    assert agg["blended_margin_pct"] == 10.0


def test_format_batch_reports_missing_and_no_sales():
    items = [{"asin": "A", "gross_profit": -5, "sales_amount": 0, "units": 0}]
    text, agg = profit_summary.format_batch(
        ["A", "B"], items, ["B：未返回数据"],
        "2026-10-01", "2026-10-29", "CNY", False,
    )
    assert "有数据 ASIN 1 个" in text
    assert "无数据/失败 1 个" in text
    assert "B：未返回数据" in text
    assert agg["blended_margin_pct"] is None
    assert "无销售额" in text


if __name__ == "__main__":
    import traceback

    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except Exception:
            failed += 1
            print(f"[FAIL] {fn.__name__}")
            traceback.print_exc()
    print(f"\n{len(fns) - failed}/{len(fns)} 通过")
    sys.exit(1 if failed else 0)
