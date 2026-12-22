"""接口返回行的近 N 天筛选测试（含字段名回退）。"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import row_filter  # noqa: E402


def test_filter_recent_and_fallback_field():
    today = date.today()
    rows = [
        {"id": 1, "create_time": f"{today.isoformat()} 10:00:00"},
        {"id": 2, "create_time": f"{(today - timedelta(days=1)).isoformat()} 09:00:00"},
        {"id": 3, "create_time": f"{(today - timedelta(days=10)).isoformat()} 09:00:00"},
    ]
    # 模型传了 creator_time，但返回行只有 create_time，应自动回退
    matched, info = row_filter.filter_recent_rows(rows, 3, "creator_time")
    assert info["field"] == "create_time"
    assert [r["id"] for r in matched] == [1, 2]


def test_filter_nested_groups():
    today = date.today().isoformat()
    data = {
        "total": 2,
        "list": [
            {"group": "A", "create_time": today, "items": [{"id": 1}]},
            {"group": "B", "create_time": today, "items": [{"id": 2}]},
        ],
    }
    matched, info = row_filter.filter_recent_rows(data, 3)
    assert info["field"] == "create_time"
    assert len(matched) == 2
    assert all("items" in row for row in matched)


def test_group_header_date_is_preserved():
    today = date.today().isoformat()
    data = [{
        "id": 1, "create_time": f"{today} 11:00:00",
        "items": [{"id": 11, "product_name": "P"}],
    }]
    matched, info = row_filter.filter_recent_rows(data, 3, "creator_time")
    assert info["field"] == "create_time"
    assert matched and matched[0]["create_time"].startswith(today)


def test_no_date_field_returns_all():
    rows = [{"id": 1, "name": "x"}]
    matched, info = row_filter.filter_recent_rows(rows, 3)
    assert matched == rows
    assert info["field"] is None


def test_parse_dates():
    assert row_filter.parse_row_date("2026-10-30 12:00:00") == date(2026, 10, 30)
    assert row_filter.parse_row_date("2026/10/30") is None
    assert row_filter.parse_row_date("") is None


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
