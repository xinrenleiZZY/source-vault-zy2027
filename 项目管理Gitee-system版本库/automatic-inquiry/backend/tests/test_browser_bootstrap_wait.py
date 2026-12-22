from pathlib import Path

import pytest

from app import accounts, handlers


@pytest.mark.asyncio
async def test_manual_login_wait_continues_after_browser_verification(monkeypatch):
    account = accounts.BrowserAccount(
        id="no1",
        name="账户 NO1",
        username="parent:child",
        password="secret",
        profile_dir=Path("profile-1"),
        cdp_base="http://127.0.0.1:6901",
    )
    probes = iter([
        {"login": {"logged_in": False}},
        {"login": {"logged_in": False}},
        {"login": {"logged_in": True, "account": "parent:child"}},
    ])
    progress: list[str] = []

    async def fake_probe(_account, fresh=False):
        assert fresh is False
        return next(probes)

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(handlers.browser_accounts, "probe", fake_probe)
    monkeypatch.setattr(handlers.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(handlers.queue, "progress", lambda _job, text: progress.append(text))

    status = await handlers._wait_for_manual_login(account, "job-1", 30)

    assert status["login"]["logged_in"] is True
    assert status["login"]["account"] == "parent:child"
    assert progress


@pytest.mark.asyncio
async def test_bootstrap_refreshes_login_page_and_retries_after_manual_timeout(
    monkeypatch,
):
    account = accounts.BrowserAccount(
        id="no1",
        name="账户 NO1",
        username="parent:child",
        password="secret",
        profile_dir=Path("profile-1"),
        cdp_base="http://127.0.0.1:6901",
    )
    login_calls: list[dict] = []
    wait_calls = 0
    progress: list[str] = []

    monkeypatch.setattr(
        handlers.accounts, "get_account", lambda _account_id: account
    )

    async def fake_start(_account):
        return {"ok": True}

    async def fake_probe(_account, fresh=False):
        assert fresh is True
        return {
            "login": {"logged_in": False},
            "counts": {"chat": 1},
            "verdict": {},
        }

    async def fake_call(command, args, timeout=0):
        if command == "browser.login":
            login_calls.append(dict(args))
            return {"stage": "captcha", "detail": "请人工完成滑块"}
        raise AssertionError(f"unexpected bridge command: {command}")

    async def fake_wait(_account, _job_id, _timeout_sec):
        nonlocal wait_calls
        wait_calls += 1
        if wait_calls == 1:
            raise handlers._ManualLoginTimeout("首次等待超时")
        return {
            "login": {"logged_in": True, "account": "parent:child"},
            "counts": {"chat": 1},
            "verdict": {},
        }

    async def fake_monitor(*_args, **_kwargs):
        return {"ok": True}

    monkeypatch.setattr(handlers.browser_accounts, "start", fake_start)
    monkeypatch.setattr(handlers.browser_accounts, "probe", fake_probe)
    monkeypatch.setattr(handlers.bridge, "call", fake_call)
    monkeypatch.setattr(handlers, "_wait_for_manual_login", fake_wait)
    monkeypatch.setattr(handlers.account_monitor, "start", fake_monitor)
    monkeypatch.setattr(
        handlers.queue, "progress", lambda _job, text: progress.append(text)
    )

    result = await handlers._browser_bootstrap({
        "_accountId": "no1",
        "_jobId": "job-retry",
    })

    assert len(login_calls) == 2
    assert login_calls[0]["refreshFirst"] is False
    assert login_calls[1]["refreshFirst"] is True
    assert result["login_retry"]["attempted"] is True
    assert not result["login_retry"].get("exhausted")
    assert result["login_state"]["logged_in"] is True
    assert any("刷新登录页并重新登录" in text for text in progress)
