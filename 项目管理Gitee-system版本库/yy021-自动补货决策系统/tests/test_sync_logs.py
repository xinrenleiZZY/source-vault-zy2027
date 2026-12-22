"""同步日志手动触发接口 + 产品列表全字段回归测试"""

from fastapi.testclient import TestClient

from app.main import app
from app.tasks import sync_sequence
from app.tasks import sync_tasks


def test_trigger_sync_runs_in_background(monkeypatch):
    async def fake_sync():
        return None

    # 同步清单是单一事实来源（app/tasks/sync_sequence.py），每次调用重新解析 runner，
    # 因此这里替换 sync_tasks.sync_products 即可让 product 步骤走假实现。
    monkeypatch.setattr(sync_tasks, "sync_products", fake_sync)

    with TestClient(app) as client:
        resp = client.post("/api/v1/sync-logs/run", params={"sync_type": "product"})
        assert resp.status_code == 200, resp.text
        assert resp.json()["sync_type"] == "product"

        # 未知类型应报错
        resp = client.post("/api/v1/sync-logs/run", params={"sync_type": "unknown"})
        assert resp.status_code == 400


def test_sync_types_endpoint_matches_daily_sequence():
    """按钮清单由后端下发，且与每日定时清单同序（页面不再硬编码）"""
    from app.services.station_registry import configured_profile_keys

    with TestClient(app) as client:
        resp = client.get("/api/v1/sync-logs/types")
        assert resp.status_code == 200, resp.text
        body = resp.json()

    keys = [t["key"] for t in body["types"]]
    assert keys == [s.key for s in sync_sequence.daily_sync_steps()]
    expected_full = [s.key for s in sync_sequence.full_sync_steps()]
    assert body["full_sync_keys"] == expected_full
    assert "acos" not in body["full_sync_keys"]
    assert body["full_sync_type"] == "daily_full"
    assert body["parallel"] is True
    assert len(body["station_routes"]) == 14
    assert isinstance(body["station_config_errors"], list)
    assert len(body["schedules"]) == len(sync_sequence.daily_sync_steps())
    assert len(body["risk_controls"]) == len(configured_profile_keys())
    assert body["risk_cooldown_seconds"] == 7200
    for item in body["types"]:
        assert item["label"] and item["note"]
        assert item["schedule"]
    assert all("depends_on" in item and "resources" in item for item in body["types"])
    assert body["types"][0]["schedule"] == "每 5 分钟"
    assert body["types"][-1]["schedule"] == "仅手动"


def test_sync_schedule_config_and_refresh_status_endpoints():
    with TestClient(app) as client:
        updated = client.put(
            "/api/v1/sync-logs/schedules/product",
            json={"interval_minutes": 5, "enabled": True, "timeout_seconds": 900},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["interval_minutes"] == 5

        status = client.get("/api/v1/sync-logs/refresh-status")
        assert status.status_code == 200, status.text
        assert "revision" in status.json()
        assert "pending_events" in status.json()


def test_sync_automation_control_endpoint():
    with TestClient(app) as client:
        current = client.get("/api/v1/sync-logs/automation")
        assert current.status_code == 200, current.text
        body = current.json()
        assert body["window_start"] == "08:00"
        assert body["window_end"] == "21:00"

        stopped = client.post("/api/v1/sync-logs/automation/stop")
        assert stopped.status_code == 200, stopped.text
        assert stopped.json()["enabled"] is False


def test_trigger_run_all_uses_daily_sequence(monkeypatch):
    """一键全量同步按每日定时清单提交（此处替换编排函数，避免真的去拉领星数据）"""
    captured: dict = {}

    async def fake_run_all(steps=None, *, reserved=False):
        try:
            captured["steps"] = [s.key for s in (steps or sync_sequence.full_sync_steps())]
            return {"total": len(captured["steps"])}
        finally:
            sync_sequence.release_full_sync()

    monkeypatch.setattr(sync_sequence, "run_all_daily_sync", fake_run_all)

    with TestClient(app) as client:
        resp = client.post("/api/v1/sync-logs/run-all")

    if resp.status_code == 409:
        # 库里恰好有同步在 running 时按设计拒绝并发（force=true 可强制）
        assert "正在执行" in resp.json()["detail"]
        return
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == len(sync_sequence.full_sync_steps())
    assert body["sync_type"] == "daily_full"
    assert body["steps"] == [s.key for s in sync_sequence.full_sync_steps()]


def test_products_list_returns_full_fields():
    with TestClient(app) as client:
        resp = client.get("/api/v1/products", params={"limit": 3})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert "total" in body and "items" in body
        assert body["items"]
        item = body["items"][0]
        for key in ("asin", "msku", "local_sku", "fnsku", "listing_title", "price",
                    "thirty_volume", "afn_fulfillable_quantity", "rank", "stars",
                    "reviews_num", "tags", "supplier_name", "cost_price", "operator"):
            assert key in item, f"缺少字段 {key}"
