"""门户 SSO 展示资料与失败回退回归测试。"""

import pytest
from starlette.requests import Request

from app import config, security
from app.api import auth


def test_avatar_relative_url_uses_portal_origin(monkeypatch):
    monkeypatch.setattr(config, "PORTAL_API_BASE_URL", "http://portal.example:6690")

    assert (
        security.normalize_portal_avatar_url("/static/avatars/user.png")
        == "http://portal.example:6690/static/avatars/user.png"
    )


def test_avatar_absolute_url_is_preserved(monkeypatch):
    monkeypatch.setattr(config, "PORTAL_API_BASE_URL", "http://portal.example:6690")
    url = "https://cdn.example/avatar.png"

    assert security.normalize_portal_avatar_url(url) == url


def test_avatar_rejects_unsafe_protocol(monkeypatch):
    monkeypatch.setattr(config, "PORTAL_API_BASE_URL", "http://portal.example:6690")

    assert security.normalize_portal_avatar_url("javascript:alert(1)") is None
    assert security.normalize_portal_avatar_url("//evil.example/avatar.png") is None


def test_normalize_user_returns_absolute_avatar_url(monkeypatch):
    monkeypatch.setattr(config, "PORTAL_API_BASE_URL", "http://portal.example:6690")

    user = security.normalize_user({
        "sub": "admin",
        "avatar_url": "/static/avatars/admin.png",
    })

    assert user["avatar_url"] == "http://portal.example:6690/static/avatars/admin.png"


def test_portal_profile_fetch_reads_avatar_from_account_api(monkeypatch):
    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {
                "id": 1,
                "username": "admin",
                "display_name": "门户管理员",
                "avatar_url": "/static/avatars/admin.png",
            }

    monkeypatch.setattr(config, "PORTAL_PROFILE_URL", "http://portal.example:6690/api/auth/me")
    monkeypatch.setattr(config, "PORTAL_API_BASE_URL", "http://portal.example:6690")
    seen = {}

    def fake_get(url, **kwargs):
        seen["url"] = url
        seen.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(security.httpx, "get", fake_get)
    profile = security._fetch_portal_profile_sync("portal-token")

    assert seen["url"] == "http://portal.example:6690/api/auth/me"
    assert seen["headers"]["Authorization"] == "Bearer portal-token"
    assert profile["avatar_url"] == "http://portal.example:6690/static/avatars/admin.png"


@pytest.mark.asyncio
async def test_current_user_prefers_portal_profile_api_avatar(monkeypatch):
    security._PROFILE_CACHE.clear()
    monkeypatch.setattr(config, "PORTAL_PROFILE_CACHE_SEC", 300)
    monkeypatch.setattr(security, "verify_token", lambda _token: {
        "sub": "admin",
        "display_name": "旧显示名",
        "avatar_url": "/static/avatars/old.png",
    })
    monkeypatch.setattr(security.jwt, "get_unverified_header", lambda _token: {
        "alg": "RS256",
    })

    monkeypatch.setattr(security, "_fetch_portal_profile_sync", lambda _token: {
        "display_name": "门户管理员",
        "avatar_url": "http://portal.example:6690/static/avatars/new.png",
    })

    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/api/auth/me",
        "headers": [(b"cookie", b"jwt_token=test-token")],
    })
    user = await security.get_current_user(request)

    assert user["display_name"] == "门户管理员"
    assert user["avatar_url"] == "http://portal.example:6690/static/avatars/new.png"
    security._PROFILE_CACHE.clear()


def test_sso_profile_does_not_re_sign_portal_rs256_token(monkeypatch):
    monkeypatch.setattr(config, "PORTAL_API_BASE_URL", "http://portal.example:6690")
    monkeypatch.setattr(config, "ALLOW_DEV_LOGIN", True)
    token = security.issue_token("admin", 1, ["admin"], "旧显示名")

    enriched = security.attach_portal_profile(token, {
        "display_name": "门户管理员",
        "avatar_url": "/static/avatars/admin.png",
    })
    user = security.normalize_user(security.verify_token(enriched))

    assert enriched == token
    assert user["username"] == "admin"
    assert user["roles"] == ["admin"]
    assert user["display_name"] == "旧显示名"


def test_local_hs256_token_is_rejected_when_dev_login_disabled(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_DEV_LOGIN", True)
    token = security.issue_token("admin", 1, ["admin"], "系统管理员")
    monkeypatch.setattr(config, "ALLOW_DEV_LOGIN", False)

    with pytest.raises(security.HTTPException) as exc:
        security.verify_token(token)

    assert exc.value.status_code == 401


def test_sso_failure_returns_to_login_instead_of_redirect_loop():
    response = auth._login_error("/customers?page=2", "企业门户暂时不可用")

    assert response.status_code == 302
    assert response.headers["location"].startswith("/login?")
    assert "redirect=%2Fcustomers%3Fpage%3D2" in response.headers["location"]
    assert "sso=error" in response.headers["location"]


@pytest.mark.asyncio
async def test_sso_exchange_falls_back_to_portal_when_host_agent_is_down(monkeypatch):
    monkeypatch.setattr(config, "HOST_AGENT_REMOTE", True)

    async def fail_host_agent(_code):
        raise auth.hostcontrol.HostAgentError("宿主代理不可用")

    async def direct_exchange(code):
        assert code == "one-time-code"
        return 200, {"access_token": "portal-token"}

    monkeypatch.setattr(
        auth.hostcontrol.host_agent, "portal_exchange", fail_host_agent,
    )
    monkeypatch.setattr(auth, "_post_portal_exchange", direct_exchange)

    status_code, payload = await auth._exchange_portal_code("one-time-code")

    assert status_code == 200
    assert payload["access_token"] == "portal-token"


@pytest.mark.asyncio
async def test_sso_exchange_does_not_replay_rejected_code(monkeypatch):
    monkeypatch.setattr(config, "HOST_AGENT_REMOTE", True)

    async def rejected_host_agent(code):
        assert code == "expired-code"
        return {"status": 401, "data": {"detail": "授权码无效或已过期"}}

    async def unexpected_direct_exchange(_code):
        raise AssertionError("门户已拒绝 code，不应再次直连交换")

    monkeypatch.setattr(
        auth.hostcontrol.host_agent, "portal_exchange", rejected_host_agent,
    )
    monkeypatch.setattr(auth, "_post_portal_exchange", unexpected_direct_exchange)

    status_code, payload = await auth._exchange_portal_code("expired-code")

    assert status_code == 401
    assert payload["detail"] == "授权码无效或已过期"
