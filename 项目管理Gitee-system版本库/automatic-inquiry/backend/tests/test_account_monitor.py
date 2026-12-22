from pathlib import Path

import pytest

from app import account_monitor, accounts


@pytest.mark.asyncio
async def test_same_login_shares_primary_monitor(monkeypatch):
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
        credentials_own=False,
    )
    monkeypatch.setattr(accounts, "list_accounts", lambda: [first, second])

    def fake_local(account):
        if account.id == "no1":
            return {
                "ok": True,
                "alive": True,
                "pid": 1234,
                "tail": [],
            }
        return {"ok": False, "alive": False, "pid": None, "tail": []}

    monkeypatch.setattr(account_monitor, "_local_status", fake_local)

    shared = account_monitor.status(second)
    result = await account_monitor.stop(second)

    assert shared["alive"] is True
    assert shared["shared_from"] == "no1"
    assert result["ok"] is True
    assert result["shared_from"] == "no1"
    assert "不停止共享监听" in result["note"]

