"""门户身份准入、细粒度权限和对象归属回归测试。"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import config, rbac, security
from app.api import browser as browser_api
from app.api import data as data_api
from app.api import pricing_templates


def _user(
    *identities: str,
    username: str = "buyer",
    permissions: list[str] | None = None,
) -> dict:
    return {
        "username": username,
        "roles": list(identities),
        "positions": [],
        "_portal_permissions": list(permissions or []),
    }


def test_normalize_user_accepts_position_code_objects():
    user = security.normalize_user({
        "sub": "buyer",
        "roles": [{"role_code": "position_procurement"}],
        "positions": [
            {"code": "department_manager"},
            {"position_code": "position_procurement"},
        ],
    })

    assert user["roles"] == ["position_procurement"]
    assert user["positions"] == [
        "department_manager",
        "position_procurement",
    ]


@pytest.mark.asyncio
async def test_user_without_ais_permission_returns_404(monkeypatch):
    async def other_app_permissions(_token):
        return frozenset({"crm:customer:read"})

    monkeypatch.setattr(rbac, "portal_permissions", other_app_permissions)

    with pytest.raises(HTTPException) as exc:
        await rbac.access_state(_user("user"), "token")

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_role_names_do_not_bypass_portal_permission_lookup(monkeypatch):
    async def task_permission(_token):
        return frozenset({"ais:task:read"})

    monkeypatch.setattr(rbac, "portal_permissions", task_permission)
    state = await rbac.access_state(_user("admin"), "token")

    assert state.permissions == frozenset({"ais:task:read"})
    assert rbac.can_access_permission(
        state.user, state.permissions, "ais:task:read",
    )
    assert not rbac.can_access_permission(
        state.user, state.permissions, "ais:monitor:execute",
    )


def test_data_scope_is_permission_based():
    own_user = _user(
        "department_manager",
        permissions=["ais:pricing_plan:update"],
    )
    all_user = _user(
        "position_procurement",
        permissions=["ais:pricing_plan:update", "ais:data_scope:all"],
    )

    assert not rbac.can_access_owner(own_user, "someone-else")
    assert rbac.can_access_owner(all_user, "someone-else")


def test_permission_check_has_no_identity_deny_list():
    user = _user("user")
    permissions = {
        "ais:task:execute",
        "ais:monitor:execute",
        "ais:settings:update",
    }

    assert rbac.can_access_permission(user, permissions, "ais:task:execute")
    assert rbac.can_access_permission(user, permissions, "ais:monitor:execute")
    assert rbac.can_access_permission(user, permissions, "ais:settings:update")


def test_api_request_permission_mapping():
    prefix = config.PORTAL_APP_CODE
    assert rbac.permission_for_request("GET", "/api/data/stats") == (
        f"{prefix}:dashboard:read"
    )
    assert rbac.permission_for_request(
        "GET", "/api/campaigns/123/price-report.csv",
    ) == f"{prefix}:task:export"
    assert rbac.permission_for_request(
        "POST", "/api/browser/accounts/no1/monitor/start",
    ) == f"{prefix}:monitor:execute"
    assert rbac.permission_for_request(
        "GET", "/api/phrases",
    ) == f"{prefix}:phrase:read"
    assert rbac.permission_for_request(
        "GET", "/api/browser/accounts/basic",
    ) == f"{prefix}:monitor:read"


def test_portal_manifest_file_matches_runtime_catalog_codes():
    path = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "portal"
        / "ais-permissions.json"
    )
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["app_code"] == config.PORTAL_APP_CODE
    assert {
        item["code"] for item in payload["permissions"]
    } == {
        item["code"] for item in rbac.PERMISSIONS
    }


def test_pricing_template_update_only_allows_owner(monkeypatch):
    template = {
        "id": 8,
        "name": "采购方案",
        "created_by": "owner",
    }
    monkeypatch.setattr(
        pricing_templates.store,
        "get_pricing_template",
        lambda _id: dict(template),
    )
    body = pricing_templates.PricingTemplateBody(
        name="采购方案",
        send_mode="dry",
        inquiry_count=5,
        slice_per_round=1,
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            pricing_templates.update_template(
                8, body, _user("position_procurement", username="other"),
            )
        )

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_legacy_endpoint_dependency_no_longer_checks_identity():
    user = await security.require_admin_or_gm(_user("department_manager"))
    assert user["username"] == "buyer"

    buyer = await security.require_admin_or_gm(_user("position_procurement"))
    assert buyer["username"] == "buyer"


@pytest.mark.asyncio
async def test_customer_endpoint_forces_procurement_owner_scope(monkeypatch):
    captured: dict = {}

    monkeypatch.setattr(
        data_api.rbac,
        "visible_campaign_ids",
        lambda _user: {7, 9},
    )

    def fake_customers(*_args, **kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(data_api.repo, "customers", fake_customers)
    monkeypatch.setattr(data_api.store, "flags_map", lambda _campaign_id: {})
    monkeypatch.setattr(data_api.store, "get_campaign_creators", lambda: {})
    monkeypatch.setattr(
        data_api.repo,
        "customer_campaign_ids",
        lambda _keys, _account_id: {},
    )

    result = await data_api.customers(
        keyword=None,
        limit=500,
        offset=0,
        campaign_id=None,
        date_from=None,
        date_to=None,
        account_id=None,
        created_by="someone-else",
        result_filter=None,
        user=_user("position_procurement"),
    )

    assert captured["campaign_ids"] == [7, 9]
    assert result["items"] == []


@pytest.mark.asyncio
async def test_basic_browser_accounts_returns_only_form_fields(monkeypatch):
    class Account:
        id = "no1"
        name = "账户 NO1"
        username = "buyer"
        cdp_port = 6901
        credentials_own = False

    monkeypatch.setattr(
        browser_api.accounts,
        "list_accounts",
        lambda: [Account()],
    )

    result = await browser_api.basic_accounts(user={})

    assert result == {
        "items": [{
            "id": "no1",
            "name": "账户 NO1",
            "username": "buyer",
            "cdp_port": 6901,
            "using_fallback_credentials": True,
        }]
    }
