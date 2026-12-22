import asyncio
from pathlib import Path

import pytest

from app import accounts, config, store
from app.queue import JobQueue, handler


@pytest.mark.asyncio
async def test_jobs_run_concurrently_across_account_lanes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    first = accounts.BrowserAccount(
        id="no1",
        name="账户 NO1",
        username="parent:first",
        password="secret",
        profile_dir=Path("profile-1"),
        cdp_base="http://127.0.0.1:6901",
    )
    second = accounts.BrowserAccount(
        id="no2",
        name="账户 NO2",
        username="parent:second",
        password="secret",
        profile_dir=Path("profile-2"),
        cdp_base="http://127.0.0.1:6902",
    )
    by_id = {first.id: first, second.id: second}
    monkeypatch.setattr(accounts, "list_accounts", lambda: [first, second])
    monkeypatch.setattr(accounts, "get_account", lambda account_id=None: by_id[account_id])

    both_started = asyncio.Event()
    started: set[str] = set()

    @handler("test.parallel_account")
    async def _parallel(payload: dict) -> dict:
        account_id = str(payload["_accountId"])
        started.add(account_id)
        if len(started) == 2:
            both_started.set()
        await asyncio.wait_for(both_started.wait(), timeout=1)
        return {"account_id": account_id}

    queue = JobQueue()
    await queue.start()
    try:
        first_job = await queue.submit(
            "test.parallel_account", {}, account_id=first.id
        )
        second_job = await queue.submit(
            "test.parallel_account", {}, account_id=second.id
        )
        for _ in range(60):
            first_state = store.get_job(first_job["id"])
            second_state = store.get_job(second_job["id"])
            if first_state["status"] == second_state["status"] == "done":
                break
            await asyncio.sleep(0.05)
    finally:
        await queue.stop()

    assert started == {"no1", "no2"}
    assert store.get_job(first_job["id"])["status"] == "done"
    assert store.get_job(second_job["id"])["status"] == "done"


def test_pending_campaign_job_is_scoped_by_campaign_and_account(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    first = store.create_job(
        "campaign.fullauto.flow",
        {"id": 1000000001},
        "tester",
        account_id="no2",
    )
    store.create_job(
        "campaign.fullauto.flow",
        {"id": 9},
        "tester",
        account_id="no2",
    )

    pending = store.find_pending_campaign_job(
        1000000001, "campaign.fullauto.flow", "no2"
    )
    assert pending["id"] == first["id"]
    assert store.find_pending_campaign_job(
        1000000001, "campaign.fullauto.flow", "no3"
    ) is None
