import time

import pytest

from app import config, store
from app.api import flows as flows_api


@pytest.mark.asyncio
async def test_live_dashboard_groups_flows_by_account(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    monkeypatch.setattr(
        flows_api.repo, "list_campaigns",
        lambda *_args, **_kwargs: [
            {"id": 91, "name": "实时大屏测试", "status": "running", "stage": "collecting"}
        ],
    )

    async def fake_runtime_map(account_list):
        return {
            account.id: {
                "online": account.id == "no2",
                "cdp": {"reachable": account.id == "no2"},
            }
            for account in account_list
        }

    monkeypatch.setattr(flows_api, "_browser_runtime_map", fake_runtime_map)
    store.set_campaign_account(91, "no2")
    flow = store.create_flow_run(91, {"id": 91})
    step = store.create_flow_step(
        flow["id"], 91, 1, "collect", {"id": 91}, run_after=0
    )
    job = store.create_job("flow.step", {"step_id": step["id"]}, priority=20)
    now = int(time.time() * 1000)
    store.update_job(
        job["id"], status="done", started_at=now - 1200,
        finished_at=now - 200,
    )
    store.update_flow_step(step["id"], status="done", result={"ok": True})
    store.update_flow_run(flow["id"], status="running")

    data = await flows_api.flow_dashboard(60, "no2", {"username": "tester"})

    assert data["metrics"]["active_flows"] == 1
    assert data["flows"][0]["campaign_name"] == "实时大屏测试"
    assert data["flows"][0]["account_id"] == "no2"
    assert data["flows"][0]["steps"][0]["duration_ms"] == 1000
    assert data["metrics"]["active_accounts"] == 1


@pytest.mark.asyncio
async def test_live_dashboard_keeps_online_browser_as_idle_session(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    monkeypatch.setattr(
        flows_api.repo, "list_campaigns", lambda *_args, **_kwargs: [],
    )

    async def fake_runtime_map(account_list):
        return {
            account.id: {
                "online": account.id == "no2",
                "cdp": {"reachable": account.id == "no2"},
            }
            for account in account_list
        }

    monkeypatch.setattr(flows_api, "_browser_runtime_map", fake_runtime_map)
    now = int(time.time() * 1000)
    boot = store.create_job(
        "browser.bootstrap", {"_accountId": "no2"}, created_by="tester",
    )
    store.update_job(
        boot["id"], status="done", started_at=now - 60_000,
        finished_at=now - 50_000,
        result={"chat": {"ok": True}, "monitor": {"ok": True}},
    )

    data = await flows_api.flow_dashboard(60, "no2", {"username": "tester"})
    account = next(item for item in data["accounts"] if item["id"] == "no2")

    assert account["id"] == "no2"
    assert account["activity_status"] == "idle"
    assert account["session"]["started_at"] == now - 60_000
    assert account["session"]["monitor_ok"] is True
    assert data["metrics"]["active_accounts"] == 1

