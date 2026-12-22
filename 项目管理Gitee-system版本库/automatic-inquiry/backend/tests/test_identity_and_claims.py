from pathlib import Path

import pytest

from app import accounts, config, store


@pytest.mark.asyncio
async def test_same_identity_lanes_are_serialized(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    first = accounts.BrowserAccount(
        id="no1",
        name="账户 NO1",
        username="same-account",
        password="secret",
        profile_dir=Path("profile-1"),
        cdp_base="http://127.0.0.1:6901",
    )
    second = accounts.BrowserAccount(
        id="no2",
        name="账户 NO2",
        username="same-account",
        password="secret",
        profile_dir=Path("profile-2"),
        cdp_base="http://127.0.0.1:6902",
    )
    by_id = {first.id: first, second.id: second}
    monkeypatch.setattr(accounts, "list_accounts", lambda: [first, second])
    monkeypatch.setattr(
        accounts, "get_account", lambda account_id=None: by_id[account_id]
    )

    active = 0
    max_active = 0

    from app.queue import JobQueue, handler

    @handler("test.identity")
    async def _run(_payload):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await __import__("asyncio").sleep(0.12)
        active -= 1
        return {"ok": True}

    q = JobQueue()
    await q.start()
    try:
        left = await q.submit("test.identity", {}, account_id="no1")
        right = await q.submit("test.identity", {}, account_id="no2")
        for _ in range(100):
            states = [store.get_job(left["id"]), store.get_job(right["id"])]
            if all(item["status"] == "done" for item in states):
                break
            await __import__("asyncio").sleep(0.03)
    finally:
        await q.stop()

    assert max_active == 1
    assert store.get_job(left["id"])["status"] == "done"
    assert store.get_job(right["id"])["status"] == "done"


def test_job_claim_is_single_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    job = store.create_job(
        "test.claim", {"_accountId": "no1"}, account_id="no1"
    )

    first = store.claim_next_job("no1", "worker-a", 60)
    second = store.claim_next_job("no1", "worker-b", 60)

    assert first["id"] == job["id"]
    assert first["claimed_by"] == "worker-a"
    assert second is None
