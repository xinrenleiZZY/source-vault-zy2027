"""ASIN 指定时间段经营指标接口测试（不调用真实领星服务）。"""

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import analysis
from app.database import get_session
from app.services.asin_period_performance import _build_payload, aggregate_profit_records
from app.services.lx_station import StationError


def test_profit_payload_uses_requested_asin_and_inclusive_dates():
    payload = _build_payload("B076CD95WM", "2026-01-01", "2026-04-25")

    assert payload["startDate"] == "2026-01-01"
    assert payload["endDate"] == "2026-04-25"
    assert payload["searchField"] == "asin"
    assert payload["searchValue"] == ["B076CD95WM"]


def test_aggregate_profit_records_filters_asin_and_weights_multiple_rows():
    records = [
        {
            "asins": "B076CD95WM",
            "grossProfit": "30",
            "grossRate": "0.20",
            "totalSalesQuantity": "10",
            "totalSalesAmount": "40",
        },
        {
            "asins": "B076CD95WM",
            "grossProfit": "24",
            "grossRate": "0.30",
            "totalSalesQuantity": "5",
            "totalSalesAmount": "80",
        },
        {
            "asins": "B0OTHER000",
            "grossProfit": "999",
            "grossRate": "0.99",
            "totalSalesQuantity": "999",
            "totalSalesAmount": "999",
        },
    ]

    result = aggregate_profit_records("B076CD95WM", records)

    assert result == {
        "gross_profit": 54.0,
        "gross_rate": 0.266667,
        "sales_quantity": 15,
        "sales_amount": 120.0,
        "ad_spend": None,
    }


class _FakeResult:
    def __init__(self, product):
        self.product = product

    def scalar_one_or_none(self):
        return self.product


class _FakeSession:
    def __init__(self, product):
        self.product = product

    async def execute(self, _query):
        return _FakeResult(self.product)


def _test_client(monkeypatch, fake_fetch):
    test_app = FastAPI()
    test_app.include_router(analysis.router, prefix="/api/v1/analysis")
    product = SimpleNamespace(
        asin="B076CD95WM",
        product_name="Moon Boat-EA枫叶1100片 20版-亚拼希",
        local_name=None,
    )

    async def override_session():
        yield _FakeSession(product)

    test_app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(analysis, "fetch_asin_period_profit", fake_fetch)
    return TestClient(test_app)


def test_period_performance_endpoint_returns_exact_business_json(monkeypatch):
    called = {}

    def fake_fetch(asin, start_date, end_date):
        called.update(asin=asin, start_date=start_date, end_date=end_date)
        return {"gross_profit": 271.74, "gross_rate": 0.2721, "sales_quantity": 58}

    with _test_client(monkeypatch, fake_fetch) as client:
        response = client.get(
            "/api/v1/analysis/period-profit",
            params={
                "asin": "b076cd95wm",
                "start_date": "2026-01-01",
                "end_date": "2026-04-25",
            },
        )

    assert response.status_code == 200, response.text
    assert set(response.json()) == {"ASIN", "品名", "时间段", "毛利润", "毛利率", "销量"}
    assert response.json() == {
        "ASIN": "B076CD95WM",
        "品名": "Moon Boat-EA枫叶1100片 20版-亚拼希",
        "时间段": "2026-01-01 至 2026-04-25",
        "毛利润": 271.74,
        "毛利率": 0.2721,
        "销量": 58,
    }
    assert called == {
        "asin": "B076CD95WM",
        "start_date": "2026-01-01",
        "end_date": "2026-04-25",
    }


def test_period_performance_post_returns_same_business_json(monkeypatch):
    def fake_fetch(_asin, _start_date, _end_date):
        return {"gross_profit": 271.74, "gross_rate": 0.2721, "sales_quantity": 58}

    with _test_client(monkeypatch, fake_fetch) as client:
        response = client.post(
            "/api/v1/analysis/period-profit",
            json={
                "asin": "b076cd95wm",
                "start_date": "2026-01-01",
                "end_date": "2026-04-25",
            },
        )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "ASIN": "B076CD95WM",
        "品名": "Moon Boat-EA枫叶1100片 20版-亚拼希",
        "时间段": "2026-01-01 至 2026-04-25",
        "毛利润": 271.74,
        "毛利率": 0.2721,
        "销量": 58,
    }


def test_period_performance_rejects_reversed_dates(monkeypatch):
    def should_not_run(*_args):
        raise AssertionError("日期非法时不应调用领星")

    with _test_client(monkeypatch, should_not_run) as client:
        response = client.get(
            "/api/v1/analysis/period-profit",
            params={
                "asin": "B076CD95WM",
                "start_date": "2026-04-25",
                "end_date": "2026-01-01",
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "开始日期不能晚于结束日期"


def test_period_performance_maps_source_failure_to_bad_gateway(monkeypatch):
    def fail_source(_asin, _start_date, _end_date):
        raise StationError("upstream unavailable")

    with _test_client(monkeypatch, fail_source) as client:
        response = client.get(
            "/api/v1/analysis/period-profit",
            params={
                "asin": "B076CD95WM",
                "start_date": "2026-01-01",
                "end_date": "2026-04-25",
            },
        )

    assert response.status_code == 502
    assert response.json()["detail"] == "经营利润数据查询失败，请稍后重试"
