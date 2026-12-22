"""物流实时库全量接口接入测试。"""

import asyncio
from datetime import date

import pytest

from app.services import logistics_arrival


def _export_response(items):
    return {
        "code": 0,
        "data": {
            "items": items,
            "total": len(items),
            "run_id": "run-test",
            "logic_version": "arrival=eta+sailing_offset_days;v2",
        },
        "meta": {"run_id": "run-test"},
    }


def test_fetch_arrival_map_requests_full_export_and_keeps_shipment_rows(monkeypatch):
    captured: dict = {}
    payload = _export_response(
        [
            {
                "ASIN": "B0HDPGH756",
                "品名": "商品A",
                "shipment_id": "FBA-A",
                "发货量": "10",
                "time": "2026-11-10",
            },
            {
                "ASIN": "b0hdpgH756",
                "品名": "商品A",
                "shipment_id": "FBA-B",
                "发货量": "20",
                "time": "2026-11-08",
            },
            {
                "ASIN": "B0HDPGH756",
                "品名": "商品A",
                "shipment_id": "FBA-B",
                "发货量": "20",
                "time": "2026-11-08",
            },
        ]
    )

    class _Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return payload

    class _Client:
        def __init__(self, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, params=None, headers=None):
            captured.update({"url": url, "params": params, "headers": headers})
            return _Response()

    monkeypatch.setattr(logistics_arrival.httpx, "AsyncClient", _Client)
    monkeypatch.setattr(logistics_arrival, "collect_raw", lambda *a, **k: None)
    monkeypatch.setattr(logistics_arrival.settings, "LOGISTICS_API_URL", "http://logistics.test")

    items, info = asyncio.run(logistics_arrival._fetch_arrival_export())
    mapping = logistics_arrival.build_earliest_arrival_map(
        items, today=date(2026, 10, 29)
    )

    assert captured["url"] == "http://logistics.test/api/v1/arrival/export"
    assert captured["params"] == {}
    assert len(items) == 2
    assert {(item["shipment_id"], item["arrival_date"].isoformat()) for item in items} == {
        ("FBA-A", "2026-11-10"),
        ("FBA-B", "2026-11-08"),
    }
    assert mapping == {"B0HDPGH756": "2026-11-08"}
    assert info["run_id"] == "run-test"


def test_parse_arrival_export_drops_past_dates_only_from_earliest_map():
    items, _info = logistics_arrival.parse_arrival_export(
        _export_response(
            [
                {
                    "ASIN": "B01FS7W9MQ",
                    "品名": "商品",
                    "shipment_id": "FBA-PAST",
                    "发货量": "10",
                    "time": "2026-10-20",
                },
                {
                    "ASIN": "B01FS7W9MQ",
                    "品名": "商品",
                    "shipment_id": "FBA-FUTURE",
                    "发货量": "10",
                    "time": "2026-11-01",
                },
            ]
        )
    )

    assert len(items) == 2
    assert logistics_arrival.build_earliest_arrival_map(
        items, today=date(2026, 10, 29)
    ) == {"B01FS7W9MQ": "2026-11-01"}


def test_parse_arrival_export_rejects_missing_shipment_id():
    with pytest.raises(RuntimeError, match="shipment_id"):
        logistics_arrival.parse_arrival_export(
            _export_response(
                [{"ASIN": "B01FS7W9MQ", "品名": "商品", "time": "2026-11-01"}]
            )
        )


def test_summarize_arrival_by_asin_time():
    items, _info = logistics_arrival.parse_arrival_export(
        _export_response(
            [
                {
                    "ASIN": "B01FS7W9MQ",
                    "品名": "商品",
                    "shipment_id": "FBA-A",
                    "发货量": "10",
                    "time": "2026-11-01",
                },
                {
                    "ASIN": "B01FS7W9MQ",
                    "品名": "商品",
                    "shipment_id": "FBA-B",
                    "发货量": "20",
                    "time": "2026-11-01",
                },
                {
                    "ASIN": "B01FS7W9MQ",
                    "品名": "商品",
                    "shipment_id": "FBA-C",
                    "发货量": "5",
                    "time": "2026-11-03",
                },
            ]
        )
    )

    assert logistics_arrival.summarize_arrival_by_asin_time(items) == [
        {
            "asin": "B01FS7W9MQ",
            "arrival_date": date(2026, 11, 1),
            "quantity": "30",
            "shipment_count": 2,
        },
        {
            "asin": "B01FS7W9MQ",
            "arrival_date": date(2026, 11, 3),
            "quantity": "5",
            "shipment_count": 1,
        },
    ]
