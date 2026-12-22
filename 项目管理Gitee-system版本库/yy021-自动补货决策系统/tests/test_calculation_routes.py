"""计算路由回归测试：/trigger/batch 与 /trigger/due 不能被 /trigger/{asin} 遮蔽"""

import asyncio

import pytest
from fastapi.testclient import TestClient

import app.api.v1.calculation as calc_api
from app.main import app
from app.tasks import sync_tasks


def _fake_stats():
    return {
        "total": 1, "due": 1, "skipped": 0, "success": 1, "failed": 0,
        "immediate": 0, "observe": 0, "pause": 0, "by_level": {}, "errors": [],
    }


@pytest.mark.integration
def test_trigger_batch_and_due_not_shadowed(monkeypatch):
    async def fake_due(progress=None):
        return _fake_stats()

    async def fake_batch(progress=None):
        return _fake_stats()

    monkeypatch.setattr(calc_api, "run_due_calculation", fake_due)
    monkeypatch.setattr(calc_api, "run_batch_calculation", fake_batch)

    with TestClient(app) as client:
        resp = client.post("/api/v1/calculation/trigger/due")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["job_id"]
        assert body["status"] == "running"

        resp = client.post("/api/v1/calculation/trigger/batch")
        assert resp.status_code == 200, resp.text
        assert resp.json()["job_id"]

        # 单 ASIN 触发仍正常（不应被 /trigger/due 或 /trigger/batch 抢占）
        resp = client.post("/api/v1/calculation/trigger/ANY_ASIN")
        assert resp.status_code == 400
        assert resp.json()["detail"] == "产品不存在"

        # 任务状态可查询
        job = client.get(f"/api/v1/calculation/jobs/{body['job_id']}")
        assert job.status_code == 200
        assert job.json()["status"] in ("running", "done")


def test_risks_and_history_endpoints():
    with TestClient(app) as client:
        resp = client.get("/api/v1/calculation/risks")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert {"stockout", "overstock", "profit"} <= set(body.keys())

        resp = client.get("/api/v1/calculation/results/ANY_ASIN/history")
        assert resp.status_code == 200, resp.text
        assert isinstance(resp.json(), list)


def test_result_detail_by_date_returns_steps_and_ai():
    """历史详情：指定日期应返回当天结果、全部步骤、当日 AI 评估与历史摘要。"""
    with TestClient(app) as client:
        overview = client.get("/api/v1/calculation/results/overview?limit=1").json()
        assert overview["items"], overview
        item = overview["items"][0]
        asin, calc_date = item["asin"], item["calc_date"]
        assert asin and calc_date

        resp = client.get(
            f"/api/v1/calculation/results/{asin}/detail?calc_date={calc_date}"
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["asin"] == asin
        assert body["calc_date"] == calc_date
        assert body["id"]
        assert body["steps"], "历史详情应包含步骤明细"
        assert body["available_dates"][0] == body["latest_calc_date"]
        assert calc_date in body["available_dates"]
        assert body["is_latest"] == (calc_date == body["latest_calc_date"])
        ai = body["ai_evaluation"]
        assert "status" in ai
        if ai.get("calculation_id") is not None:
            assert ai["calculation_id"] == body["id"]

        missing = client.get(
            f"/api/v1/calculation/results/{asin}/detail?calc_date=1999-01-01"
        )
        assert missing.status_code == 404


def test_api_health_alias():
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "ok"


def test_direct_analysis_route_does_not_enter_sync_flow(monkeypatch):
    called: dict = {}

    def unexpected_window_check(*args, **kwargs):
        raise AssertionError("立即分析不应检查定时同步窗口")

    def fake_start(run_factory, progress=None, kind=None, params=None, operator=None):
        called["kind"] = kind
        called["progress"] = progress
        run_factory().close()
        return "direct-job"

    monkeypatch.setattr(calc_api, "_start_job", fake_start)
    monkeypatch.setattr(calc_api.manual_guard, "in_sync_window", unexpected_window_check)

    registered = {
        (method, route.path)
        for route in app.routes
        for method in getattr(route, "methods", set())
    }
    assert ("POST", "/api/v1/calculation/analyze/{asin}") in registered

    resp = asyncio.run(calc_api.analyze_single_current("TEST_ASIN"))

    assert resp["job_id"] == "direct-job"
    assert called["kind"] == "single-analysis"
    assert called["progress"]["stage"] == "准备计算"


def test_advance_add_management_routes_are_registered():
    registered = {
        (method, route.path)
        for route in app.routes
        for method in getattr(route, "methods", set())
    }
    assert ("GET", "/api/v1/calculation/advance-add/management") in registered
    assert ("POST", "/api/v1/calculation/advance-add/exclusions") in registered
    assert ("DELETE", "/api/v1/calculation/advance-add/exclusions/{asin}") in registered


def test_sync_and_analyze_stops_without_calculating_when_sync_fails(monkeypatch):
    called: list[str] = []

    async def fail_sync():
        called.append("sales")
        raise RuntimeError("upstream unavailable")

    async def unexpected_sync():
        called.append("unexpected")

    async def unexpected_calculate(*args, **kwargs):
        called.append("calculate")
        return {}

    monkeypatch.setattr(sync_tasks, "sync_sales_data", fail_sync)
    monkeypatch.setattr(sync_tasks, "sync_inventory", unexpected_sync)
    monkeypatch.setattr(sync_tasks, "sync_purchase_orders", unexpected_sync)
    monkeypatch.setattr(sync_tasks, "sync_purchase_order_items", unexpected_sync)
    monkeypatch.setattr(calc_api, "_calculate_and_notify_single", unexpected_calculate)

    with pytest.raises(RuntimeError, match="同步并分析已停止"):
        asyncio.run(calc_api._run_single_with_sync("TEST_ASIN"))

    assert called == ["sales"]


def test_results_overview_and_config():
    with TestClient(app) as client:
        resp = client.get("/api/v1/calculation/results/overview?limit=5")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["total"] > 0
        assert len(body["items"]) <= 5
        first = body["items"][0]
        assert {"asin", "product_name", "purchase_score", "purchase_level",
                "suggested_qty", "inventory_days", "purchase_trigger"} <= set(first.keys())

        resp = client.get("/api/v1/config/")
        assert resp.status_code == 200, resp.text
        params = resp.json()
        assert any(p["key"] == "calc_frequencies" for p in params)

        current = next(p["value"] for p in params if p["key"] == "calc_frequencies")
        test_value = "S:1,A:3,B:5,C:7,D:14"
        try:
            resp = client.put("/api/v1/config/calc_frequencies", json={
                "key": "calc_frequencies",
                "value": test_value,
                "expected_value": str(current),
                "operator": "test",
            })
            assert resp.status_code == 200, resp.text
            assert resp.json()["value"] == test_value
        finally:
            # 集成测试连接真实配置库，必须恢复测试前值，避免污染生产参数。
            restore = client.put("/api/v1/config/calc_frequencies", json={
                "key": "calc_frequencies",
                "value": str(current),
                "expected_value": test_value,
                "operator": "test-restore",
            })
            assert restore.status_code == 200, restore.text


def test_products_pagination():
    with TestClient(app) as client:
        resp = client.get("/api/v1/products?limit=20&skip=0")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["total"] > 0
        assert len(body["items"]) <= 20
        assert {"asin", "product_name", "brand", "shop", "msku"} <= set(body["items"][0].keys())

        resp = client.get("/api/v1/products?limit=20&skip=20")
        assert resp.status_code == 200, resp.text
        assert len(resp.json()["items"]) <= 20


@pytest.mark.integration
def test_analysis_summary_and_level_trigger(monkeypatch):
    with TestClient(app) as client:
        resp = client.get("/api/v1/analysis/summary?level=S")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["level"] == "S"
        assert {"overview", "distributions", "top_sales", "risks", "items"} <= set(body.keys())
        assert body["total"] >= 0

    async def fake_level(level, progress=None):
        return {"total": 0, "due": 0, "skipped": 0, "success": 0, "failed": 0,
                "immediate": 0, "observe": 0, "pause": 0, "by_level": {}, "errors": []}

    monkeypatch.setattr(calc_api, "run_level_calculation", fake_level)
    with TestClient(app) as client:
        resp = client.post("/api/v1/calculation/trigger/level/A")
        assert resp.status_code == 200, resp.text
        assert resp.json()["job_id"]
        job = client.get(f"/api/v1/calculation/jobs/{resp.json()['job_id']}")
        assert job.status_code == 200
        assert job.json()["status"] in ("running", "done")
