"""多账户标签收敛接口回归测试。"""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import flows


@pytest.mark.asyncio
async def test_enforce_tabs_submits_one_job_per_enabled_account(monkeypatch):
    targets = [
        SimpleNamespace(id="no1", name="账户 NO1"),
        SimpleNamespace(id="no2", name="账户 NO2"),
        SimpleNamespace(id="no3", name="账户 NO3"),
    ]
    submitted = []
    audits = []

    monkeypatch.setattr(flows.accounts, "list_accounts", lambda: targets)

    async def fake_submit(
        job_type,
        payload,
        created_by,
        priority=10,
        account_id="",
    ):
        job = {
            "id": f"job-{account_id}",
            "type": job_type,
            "payload": payload,
            "created_by": created_by,
        }
        submitted.append({
            "job": job,
            "priority": priority,
            "account_id": account_id,
        })
        return job

    monkeypatch.setattr(flows.queue, "submit", fake_submit)
    monkeypatch.setattr(
        flows.store,
        "add_audit",
        lambda *args: audits.append(args),
    )

    result = await flows.enforce_tabs(
        account_id=None,
        keep_chat=1,
        user={"username": "operator"},
    )

    assert result["count"] == 3
    assert result["account_ids"] == ["no1", "no2", "no3"]
    assert [item["account_id"] for item in submitted] == ["no1", "no2", "no3"]
    assert all(item["job"]["type"] == "tabs.enforce" for item in submitted)
    assert all(item["job"]["payload"]["keepChat"] == 1 for item in submitted)
    assert all(item["job"]["created_by"] == "operator" for item in submitted)
    assert audits[-1][1] == "flow.tabs.enforce"


@pytest.mark.asyncio
async def test_enforce_tabs_can_target_one_account(monkeypatch):
    target = SimpleNamespace(id="no2", name="账户 NO2")
    monkeypatch.setattr(flows.accounts, "get_account", lambda account_id: target)

    async def fake_submit(
        job_type,
        payload,
        created_by,
        priority=10,
        account_id="",
    ):
        return {"id": "job-no2", "type": job_type, "payload": payload}

    monkeypatch.setattr(flows.queue, "submit", fake_submit)
    monkeypatch.setattr(flows.store, "add_audit", lambda *args: None)

    result = await flows.enforce_tabs(
        account_id="no2",
        keep_chat=1,
        user={"username": "operator"},
    )

    assert result["count"] == 1
    assert result["account_ids"] == ["no2"]
    assert result["jobs"][0]["job"]["id"] == "job-no2"


@pytest.mark.asyncio
async def test_enforce_tabs_rejects_unknown_account(monkeypatch):
    def missing(account_id):
        raise KeyError(account_id)

    monkeypatch.setattr(flows.accounts, "get_account", missing)

    with pytest.raises(HTTPException) as exc:
        await flows.enforce_tabs(
            account_id="missing",
            keep_chat=1,
            user={"username": "operator"},
        )

    assert exc.value.status_code == 404
