"""自动流程启动前必须先把暂停任务恢复为 running。"""

import pytest
from fastapi import HTTPException

from app import config, store
from app.api import campaigns


@pytest.mark.asyncio
async def test_auto_start_resumes_paused_campaign(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    calls: list[tuple[str, dict]] = []

    async def fake_bridge_call(
        account_id: str, cmd: str, args: dict, timeout: int = 0
    ) -> dict:
        calls.append((cmd, args))
        if cmd == "events.reconcile":
            return {"recovered": 1, "inserted": 0, "items": []}
        return {"id": args["id"], "status": "running"}

    monkeypatch.setattr(campaigns.bridge, "call_for", fake_bridge_call)
    monkeypatch.setattr(
        campaigns.repo, "get_campaign",
        lambda _cid: {"id": 8, "status": "paused"},
    )
    statuses = iter(["paused", "running"])
    monkeypatch.setattr(campaigns.repo, "campaign_status", lambda _cid: next(statuses))
    monkeypatch.setattr(campaigns, "_CAMPAIGN_STATUS_POLL_SEC", 0)

    result = await campaigns._ensure_campaign_running(8, "tester")  # noqa: SLF001

    assert result["status"] == "running"
    assert calls == [
        ("campaign.update", {"id": 8, "patch": {"status": "running"}}),
        ("events.reconcile", {"campaignId": 8}),
    ]


@pytest.mark.asyncio
async def test_auto_start_does_not_create_flow_before_status_sync(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    async def fake_bridge_call(
        account_id: str, cmd: str, args: dict, timeout: int = 0
    ) -> dict:
        return {"id": args["id"], "status": "running"}

    monkeypatch.setattr(campaigns.bridge, "call_for", fake_bridge_call)
    monkeypatch.setattr(
        campaigns.repo, "get_campaign",
        lambda _cid: {"id": 8, "status": "paused"},
    )
    monkeypatch.setattr(campaigns.repo, "campaign_status", lambda _cid: "paused")
    monkeypatch.setattr(campaigns, "_CAMPAIGN_STATUS_SYNC_TIMEOUT_SEC", 0)
    monkeypatch.setattr(campaigns, "_CAMPAIGN_STATUS_POLL_SEC", 0)

    with pytest.raises(HTTPException) as exc:
        await campaigns._ensure_campaign_running(8, "tester")  # noqa: SLF001

    assert exc.value.status_code == 503
    assert "未创建自动流程" in str(exc.value.detail)
