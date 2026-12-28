"""门户 JWT SSO：验签、角色门槛与站内回跳安全。"""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app.api.auth as auth_module
import app.security as security_module
import app.services.permission_service as permission_service_module
from app.api.auth import safe_internal_path
from app.config import settings
from app.main import app
from app.models.portal_account import PortalAccount
from app.permissions import (
    ALL_PERMISSIONS,
    PORTAL_PERMISSION_CODE_MAP,
    catalog_payload,
    local_permissions_from_portal_codes,
    system_level_from_portal_roles,
)
from app.security import make_service_token, resolve_portal_user, verify_token
from app.services.permission_service import (
    apply_role_permission_fallbacks,
    default_system_level,
    invalidate_permission_cache,
    permission_granted,
    required_api_permissions,
    sync_logged_accounts_from_portal,
)
from app.services.portal_assets import normalize_portal_avatar_url

SECRET = "test-sso-secret-that-is-long-enough"
TEST_PORTAL_USER_ID = 900_000_007


def _token(roles: list[str], *, expired: bool = False) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "tester",
        "user_id": TEST_PORTAL_USER_ID,
        "roles": roles,
        "exp": now + timedelta(minutes=-1 if expired else 30),
    }
    return jwt.encode(payload, SECRET, algorithm="HS256")


def test_permission_catalog_and_api_mapping():
    catalog = catalog_payload()
    assert len(catalog["pages"]) == 30
    assert len(catalog["functions"]) == 27
    assert len(ALL_PERMISSIONS) == 57
    assert PORTAL_PERMISSION_CODE_MAP["page.audit"] == "aiar:page_audit:read"
    assert PORTAL_PERMISSION_CODE_MAP["func.audit.export"] == "aiar:page_audit:export"
    assert {item["key"] for item in catalog["levels"]} == {
        "admin", "viewer", "data_ops", "operator", "guest", "denied",
    }
    defaults = catalog["defaults"]
    assert set(defaults["guest"]) == {"page.dashboard", "page.board"}
    assert "func.plan.manage" not in defaults["operator"]
    assert "func.calc.task_hall" in defaults["operator"]
    assert "func.calc.batch" not in defaults["operator"]
    assert "page.advance_add_manage" in defaults["operator"]
    assert "page.advance_add_manage" in defaults["viewer"]
    assert required_api_permissions(
        "/api/v1/calculation/advance-add/management", "GET"
    ) == {"page.advance_add_manage"}
    assert required_api_permissions(
        "/api/v1/calculation/advance-add/exclusions", "POST"
    ) == {"page.advance_add_manage"}
    assert required_api_permissions(
        "/api/v1/calculation/advance-add/results", "GET"
    ) == {"page.advance_add"}
    assert required_api_permissions("/api/v1/config/some_key", "PUT") == {"func.parameters.edit"}
    assert required_api_permissions("/api/v1/config/fx_realtime_enabled", "PUT") == {"func.settings.toggle"}
    assert required_api_permissions(
        "/api/v1/config/startup_animation_mode",
        "PUT",
    ) == {"func.settings.toggle"}
    assert required_api_permissions("/api/v1/sync-logs/run", "POST") == {"func.sync.run"}
    assert required_api_permissions("/api/v1/plans", "GET") == {
        "page.plan_hall",
        "page.task_hall",
    }
    assert required_api_permissions("/api/v1/plans", "POST") == {"func.plan.manage"}
    assert required_api_permissions("/api/v1/plans/asin-candidates", "POST") == {
        "page.plan_hall",
    }
    assert required_api_permissions("/api/v1/plans/12/tasks", "POST") == {
        "func.calc.task_hall",
    }
    assert required_api_permissions("/api/v1/plans/12/reports/2026-11-04/adopt", "POST") == {
        "func.result.adopt",
    }
    assert permission_granted(
        {"page.plan_hall"},
        required_api_permissions("/api/v1/plans", "POST"),
    ) is False
    assert permission_granted(
        {"func.plan.manage"},
        required_api_permissions("/api/v1/plans", "POST"),
    ) is True
    assert permission_granted(
        {"page.plan_hall"},
        required_api_permissions("/api/v1/plans/12/tasks", "POST"),
    ) is False
    assert default_system_level(["employee"]) == "guest"
    assert default_system_level(["position_amazon_operations", "employee"]) == "operator"
    assert default_system_level(["position_operations"]) == "denied"
    assert default_system_level(["department_manager"]) == "admin"
    assert default_system_level(["executive", "it"]) == "viewer"
    assert default_system_level(["unknown"]) == "denied"
    assert local_permissions_from_portal_codes([
        PORTAL_PERMISSION_CODE_MAP["page.dashboard"],
        PORTAL_PERMISSION_CODE_MAP["func.calc.single"],
        "other:ignored:read",
    ]) == {"page.dashboard", "func.calc.single"}
    assert system_level_from_portal_roles(["employee", "it"]) == "data_ops"
    assert system_level_from_portal_roles(["position_amazon_operations", "gm"]) == "viewer"


def test_advance_add_manage_permission_rollout_fallback():
    portal_permissions = {"page.dashboard"}
    for level in ("admin", "viewer", "operator"):
        assert "page.advance_add_manage" in apply_role_permission_fallbacks(
            portal_permissions, level
        )
    for level in ("data_ops", "guest", "denied"):
        assert "page.advance_add_manage" not in apply_role_permission_fallbacks(
            portal_permissions, level
        )


def test_safe_internal_path_rejects_external_and_traversal():
    assert safe_internal_path("/dashboard?tab=1") == "/dashboard?tab=1"
    assert safe_internal_path("//evil.example/path") == "/"
    assert safe_internal_path("https://evil.example") == "/"
    assert safe_internal_path("/%2F%2Fevil.example") == "/"
    assert safe_internal_path("/products/../dashboard") == "/dashboard"


def test_portal_legacy_avatar_path_is_normalized_to_api_static_url():
    normalized = normalize_portal_avatar_url(
        "/f/resources/portal/avatars/legacy/1_a1068d46.png"
    )
    assert normalized == (
        f"{settings.PORTAL_API_BASE_URL.rstrip('/')}"
        "/static/avatars/1_a1068d46.png"
    )
    assert normalize_portal_avatar_url(
        "/static/avatars/example.png"
    ).endswith("/static/avatars/example.png")


def test_verify_token_and_service_token(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    assert verify_token(_token(["user"]))["sub"] == "tester"
    service = verify_token(make_service_token())
    assert service["roles"] == []
    assert service["scopes"] == ["report:read"]


def test_verify_token_rs256_uses_portal_jwks_and_accepts_uid(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {
            "iss": "portal",
            "aud": "portal",
            "sub": "portal-user",
            "uid": TEST_PORTAL_USER_ID,
            "tid": 1,
            "sid": "session-1",
            "pv": 1,
            "jti": "token-1",
            "roles": ["运营"],
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-rsa"},
    )

    class FakeSigningKey:
        key = private_key.public_key()

    class FakeJWKClient:
        def get_signing_key_from_jwt(self, _token):
            return FakeSigningKey()

    monkeypatch.setattr(settings, "JWT_SECRET", "", raising=False)
    monkeypatch.setattr(settings, "PORTAL_JWKS_URL", "http://portal.test/jwks.json", raising=False)
    monkeypatch.setattr(settings, "PORTAL_JWT_ISSUER", "portal", raising=False)
    monkeypatch.setattr(settings, "PORTAL_JWT_AUDIENCE", "portal", raising=False)
    monkeypatch.setattr(security_module, "_portal_jwk_client", lambda: FakeJWKClient())

    payload = verify_token(token)
    assert payload["sub"] == "portal-user"
    assert payload["user_id"] == TEST_PORTAL_USER_ID


def test_sso_redirect_builds_portal_login(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    with TestClient(app) as client:
        response = client.get(
            "/api/auth/sso-redirect",
            params={"path": "/dashboard"},
            follow_redirects=False,
        )
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith("http://192.168.40.194:6690/login?")
    redirect = parse_qs(urlsplit(location).query)["redirect"][0]
    assert redirect.startswith("http://192.168.40.34:9100/api/auth/sso/callback?")
    redirect_query = parse_qs(urlsplit(redirect).query)
    assert redirect_query["path"][0] == "/dashboard?sso_checked=1"
    assert redirect_query["state"][0]
    assert settings.SSO_STATE_COOKIE_NAME in response.headers["set-cookie"]


def test_sso_callback_exchanges_code_and_sets_http_only_cookie(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    token = _token(["user"])

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"access_token": token}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr(auth_module.httpx, "AsyncClient", lambda **_kwargs: FakeClient())
    state = "signed-state-value"
    with TestClient(app) as client:
        response = client.get(
            "/api/auth/sso/callback",
            params={"code": "one-time-code", "path": "/dashboard", "state": state},
            cookies={settings.SSO_STATE_COOKIE_NAME: state},
            follow_redirects=False,
        )
    assert response.status_code == 302
    assert response.headers["location"] == "/dashboard"
    cookie = response.headers["set-cookie"].lower()
    assert f"{settings.SSO_TOKEN_COOKIE_NAME}=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_sso_callback_failure_returns_401_instead_of_looping(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"access_token": "invalid-token"}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr(auth_module.httpx, "AsyncClient", lambda **_kwargs: FakeClient())
    monkeypatch.setattr(
        auth_module,
        "verify_token",
        lambda _token: (_ for _ in ()).throw(HTTPException(status_code=401, detail="invalid")),
    )
    with TestClient(app) as client:
        response = client.get(
            "/api/auth/sso/callback",
            params={"code": "one-time-code", "path": "/dashboard", "state": "state"},
            cookies={settings.SSO_STATE_COOKIE_NAME: "state"},
            follow_redirects=False,
        )
    assert response.status_code == 401
    assert "门户登录失败" in response.text


def test_local_logout_clears_only_local_cookies(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/logout",
            cookies={
                settings.SSO_TOKEN_COOKIE_NAME: "local-token",
                settings.AUTH_CSRF_COOKIE_NAME: "csrf",
            },
        )
    assert response.status_code == 200
    cookies = response.headers.get_list("set-cookie")
    assert any(settings.SSO_TOKEN_COOKIE_NAME in item for item in cookies)
    assert any(settings.AUTH_CSRF_COOKIE_NAME in item for item in cookies)


def test_portal_logout_redirects_to_portal_logout(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    with TestClient(app) as client:
        response = client.get(
            "/api/auth/logout/portal",
            follow_redirects=False,
        )
    assert response.status_code == 302
    assert response.headers["location"] == settings.PORTAL_LOGOUT_URL


def test_csrf_protection_requires_matching_cookie_and_header(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    monkeypatch.setattr(settings, "CSRF_PROTECTION_ENABLED", True, raising=False)
    invalidate_permission_cache()
    with TestClient(app) as client:
        missing = client.post(
            "/api/v1/products/asin-lists/action",
            json={},
            cookies={settings.SSO_TOKEN_COOKIE_NAME: _token(["admin"])},
        )
        assert missing.status_code == 403
        assert "CSRF" in missing.json()["detail"]
        accepted = client.post(
            "/api/v1/products/asin-lists/action",
            json={},
            cookies={
                settings.SSO_TOKEN_COOKIE_NAME: _token(["admin"]),
                settings.AUTH_CSRF_COOKIE_NAME: "csrf-value",
            },
            headers={
                settings.AUTH_CSRF_HEADER_NAME: "csrf-value",
                "Origin": "http://192.168.40.34:9100",
            },
        )
        assert accepted.status_code in {403, 422}
        assert accepted.json().get("detail") != "CSRF 校验失败，请刷新页面后重试"


def test_me_requires_jwt(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    with TestClient(app) as client:
        assert client.get("/api/auth/me").status_code == 401
        response = client.get(
            "/api/auth/me",
            cookies={settings.SSO_TOKEN_COOKIE_NAME: _token(["user"])},
        )
    assert response.status_code == 200
    assert response.json()["username"] == "tester"
    assert response.json()["roles"] == ["user"]
    assert response.json()["app_access"] is False
    startup = response.json()["startup_animation"]
    assert set(startup) == {"enabled", "mode", "style", "allow_skip"}
    assert startup["mode"] in {"daily", "session", "always"}
    assert startup["style"] in {"light", "full"}


def test_business_api_requires_jwt(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    invalidate_permission_cache()
    with TestClient(app) as client:
        assert client.get("/api/v1/ops/alerts").status_code == 401
        response = client.get(
            "/api/v1/ops/alerts",
            cookies={settings.SSO_TOKEN_COOKIE_NAME: _token(["position_amazon_operations"])},
        )
    assert response.status_code == 200


def test_expired_and_wrong_signature_rejected(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    wrong = jwt.encode(
        {"sub": "x", "user_id": 1, "roles": [], "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "wrong-secret",
        algorithm="HS256",
    )
    with TestClient(app) as client:
        assert client.get(
            "/api/auth/me",
            cookies={settings.SSO_TOKEN_COOKIE_NAME: _token([], expired=True)},
        ).status_code == 401
        assert client.get(
            "/api/auth/me",
            cookies={settings.SSO_TOKEN_COOKIE_NAME: wrong},
        ).status_code == 401


def test_visible_role_can_pass_business_layer(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/products/asin-lists/action",
            json={},
            cookies={settings.SSO_TOKEN_COOKIE_NAME: _token(["admin"])},
        )
        # 已通过登录/门户校验，不再返回 401；后续由业务 RBAC 或参数校验决定。
        assert response.status_code in {403, 422}


def test_non_visible_role_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/products/asin-lists/action",
            json={},
            cookies={settings.SSO_TOKEN_COOKIE_NAME: _token(["采购", "p0"])},
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "当前账号无权访问本系统，请联系管理员授权"


@pytest.mark.asyncio
async def test_live_portal_check_uses_current_user_and_app_visibility(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    monkeypatch.setattr(settings, "SSO_PORTAL_USER_CHECK_ENABLED", True, raising=False)
    monkeypatch.setattr(settings, "SSO_PORTAL_USER_CACHE_SECONDS", 0, raising=False)
    monkeypatch.setattr(settings, "PORTAL_APP_ID", 2, raising=False)

    class FakeResponse:
        status_code = 200

        def __init__(self, payload):
            self.payload = payload

        def json(self):
            return self.payload

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url, **_kwargs):
            if url.endswith("/api/v1/iam/auth/me"):
                return FakeResponse({
                    "id": TEST_PORTAL_USER_ID,
                    "uid": TEST_PORTAL_USER_ID,
                    "legacy_user_id": TEST_PORTAL_USER_ID,
                    "username": "tester",
                    "display_name": "当前测试用户",
                    "avatar_url": "http://portal/avatar.png",
                    "status": "active",
                    "tenant_id": 1,
                    "roles": [{"role_code": "运营", "name": "运营"}],
                })
            if url.endswith("/api/v1/iam/auth/me/permissions"):
                return FakeResponse({
                    "items": ["aiar:page_dashboard:read"],
                    "is_platform_admin": False,
                })
            return FakeResponse([{"id": 2, "name": "自动补货决策系统"}])

    monkeypatch.setattr(security_module.httpx, "AsyncClient", lambda **_kwargs: FakeClient())
    user = verify_token(_token(["user"]))
    resolved, app_access = await resolve_portal_user(user, _token(["user"]), force=True)
    assert app_access is True
    assert resolved["roles"] == ["运营"]
    assert resolved["display_name"] == "当前测试用户"
    assert resolved["avatar_url"] == "http://portal/avatar.png"


@pytest.mark.asyncio
async def test_sync_logged_accounts_reads_iam_role_codes(monkeypatch):
    account = PortalAccount(
        portal_user_id=29,
        portal_uid=29,
        portal_tenant_id=1,
        username="Li-liujuan",
        display_name="Li-liujuan",
        avatar_url=None,
        portal_roles_json='["employee", "运营", "position_amazon_operations"]',
        system_level="operator",
        portal_is_admin=False,
    )

    class FakeScalars:
        def all(self):
            return [account]

    class FakeResult:
        def scalars(self):
            return FakeScalars()

    class FakeSession:
        committed = False

        async def execute(self, _statement):
            return FakeResult()

        async def commit(self):
            self.committed = True

    class FakeResponse:
        status_code = 200

        def json(self):
            return {
                "items": [{
                    "id": 29,
                    "username": "Li-liujuan",
                    "display_name": "Li-liujuan",
                    "status": "active",
                    "roles": [
                        {
                            "id": 2,
                            "name": "普通员工",
                            "role_code": "employee",
                        },
                        {
                            "id": 86,
                            "name": "部门主管",
                            "role_code": "department_manager",
                        },
                        {
                            "id": 72,
                            "name": "运营岗位",
                            "role_code": "position_amazon_operations",
                        },
                    ],
                }],
                "total_pages": 1,
            }

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url, **_kwargs):
            assert url.endswith("/api/v1/iam/users")
            return FakeResponse()

    monkeypatch.setattr(
        permission_service_module.httpx,
        "AsyncClient",
        lambda **_kwargs: FakeClient(),
    )
    session = FakeSession()
    result = await sync_logged_accounts_from_portal(session, "portal-token")

    assert result == {
        "matched": 1,
        "changed": 1,
        "skipped": False,
        "message": "已从门户刷新 1 个账号，更新 1 个",
    }
    assert account.portal_roles_json == (
        '["employee", "department_manager", "position_amazon_operations"]'
    )
    assert account.system_level == "admin"
    assert account.portal_is_admin is True
    assert session.committed is True
