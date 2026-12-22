import asyncio

import pytest

from app import accounts, config, store
from app.queue import JobQueue, handler


@pytest.mark.asyncio
async def test_safety_guard_blocks_next_job(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    q = JobQueue()
    executed = asyncio.Event()

    async def fake_run(job_id: str, account_id: str):
        q._currents[account_id] = {"id": job_id, "account_id": account_id}
        executed.set()
        q._currents.pop(account_id, None)

    monkeypatch.setattr(q, "_run_one", fake_run)

    async with q.safety_guard():
        assert q.idle_in_safety_guard() is True
        q._running = True
        q._queues["no1"] = asyncio.PriorityQueue()
        store.create_job(
            "test.safety", {"_accountId": "no1"}, account_id="no1"
        )
        worker = asyncio.create_task(q._loop("no1"))
        await asyncio.sleep(0.1)
        assert not executed.is_set()

    await asyncio.wait_for(executed.wait(), timeout=2)
    q._running = False
    worker.cancel()
    await asyncio.gather(worker, return_exceptions=True)


@pytest.mark.asyncio
async def test_account_lanes_parallel_but_each_lane_is_serial(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    assert len(accounts.list_accounts()) >= 2

    active: dict[str, int] = {}
    max_by_account: dict[str, int] = {}
    max_total = 0

    @handler("test.account_lane")
    async def _run(payload: dict) -> dict:
        nonlocal max_total
        account_id = str(payload["_accountId"])
        active[account_id] = active.get(account_id, 0) + 1
        max_by_account[account_id] = max(
            max_by_account.get(account_id, 0),
            active[account_id],
        )
        max_total = max(max_total, sum(active.values()))
        await asyncio.sleep(0.15)
        active[account_id] -= 1
        return {"account_id": account_id, "name": payload["name"]}

    q = JobQueue()
    await q.start()
    try:
        first = accounts.list_accounts()[0].id
        second = accounts.list_accounts()[1].id
        store.set_campaign_account(901, second)
        jobs = [
            await q.submit("test.account_lane", {"name": "a1"}, account_id=first),
            await q.submit("test.account_lane", {"name": "a2"}, account_id=first),
            await q.submit("test.account_lane", {"name": "b1"}, account_id=second),
            await q.submit("test.account_lane", {"id": 901, "name": "b2"}),
        ]
        assert jobs[-1]["payload"]["_accountId"] == second
        for _ in range(100):
            if all(store.get_job(job["id"])["status"] == "done" for job in jobs):
                break
            await asyncio.sleep(0.03)
    finally:
        await q.stop()

    assert max_by_account[first] == 1
    assert max_by_account[second] == 1
    assert max_total >= 2
    assert all(store.get_job(job["id"])["status"] == "done" for job in jobs)
