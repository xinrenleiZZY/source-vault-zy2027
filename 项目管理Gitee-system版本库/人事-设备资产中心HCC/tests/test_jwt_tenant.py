# -*- coding: utf-8 -*-
"""管理端托盘：门户新版多租户登录（tenant_ticket -> select-tenant -> token）。"""
import json

from collector import api_client
from collector import config as collector_config


class FakeTray:
    def __init__(self, config):
        self.config = config
        self.current_user = {}

    def ensure_portal_token(self):
        # 直接调用真实实现，避免测试复制逻辑。
        import admin_tray
        return admin_tray.AdminTray.ensure_portal_token(self)


def test_portal_select_tenant_request(monkeypatch):
    seen = {}

    def fake_request(server, path, payload=None, headers=None, timeout=15):
        seen.update(server=server, path=path, payload=payload)
        return {"access_token": "tenant-token"}

    monkeypatch.setattr(api_client, "_request", fake_request)
    result = api_client.portal_select_tenant(
        "http://portal.example:6681", "ticket-123", 1
    )
    assert result["access_token"] == "tenant-token"
    assert seen["path"] == "/api/v1/iam/auth/select-tenant"
    assert seen["payload"] == {"ticket": "ticket-123", "tenant_id": 1}


def test_admin_tray_selects_default_tenant(monkeypatch, tmp_path):
    monkeypatch.setattr(admin_tray := __import__("admin_tray"), "protect",
                        lambda value: "enc:" + value)
    monkeypatch.setattr(admin_tray, "unprotect",
                        lambda value: "secret" if value == "enc:secret" else "")
    monkeypatch.setattr(admin_tray, "save_config", lambda config: None)
    monkeypatch.setattr(
        api_client,
        "portal_login",
        lambda url, user, password: {
            "access_token": "",
            "requires_tenant_selection": True,
            "tenant_ticket": "ticket-abc",
            "user": {"username": "admin"},
            "tenants": [
                {"tenant_id": 8, "tenant_code": "other", "is_default": False},
                {"tenant_id": 1, "tenant_code": "hzxjt", "is_default": True},
            ],
        },
    )
    called = {}

    def fake_select(url, ticket, tenant_id):
        called.update(url=url, ticket=ticket, tenant_id=tenant_id)
        return {
            "access_token": "selected-token",
            "user": {"username": "admin", "display_name": "超管"},
        }

    monkeypatch.setattr(api_client, "portal_select_tenant", fake_select)
    tray = FakeTray({
        "portal_api_url": "http://portal.example:6681",
        "portal_username": "admin",
        "portal_password_enc": "enc:secret",
        "portal_token_enc": "",
    })
    token = tray.ensure_portal_token()
    assert token == "selected-token"
    assert called["tenant_id"] == 1
    assert called["ticket"] == "ticket-abc"
    assert tray.config["portal_tenant_id"] == 1
    assert tray.current_user["display_name"] == "超管"


def test_admin_tray_prefers_configured_tenant(monkeypatch):
    monkeypatch.setattr(admin_tray := __import__("admin_tray"), "protect",
                        lambda value: "enc:" + value)
    monkeypatch.setattr(admin_tray, "unprotect",
                        lambda value: "secret" if value == "enc:secret" else "")
    monkeypatch.setattr(admin_tray, "save_config", lambda config: None)
    monkeypatch.setattr(
        api_client, "portal_login",
        lambda url, user, password: {
            "requires_tenant_selection": True,
            "tenant_ticket": "ticket-xyz",
            "tenants": [
                {"tenant_id": 1, "is_default": True},
                {"tenant_id": 8, "is_default": False},
            ],
        },
    )
    selected = {}

    def fake_select(url, ticket, tenant_id):
        selected["tenant_id"] = tenant_id
        return {"access_token": "token-8"}

    monkeypatch.setattr(api_client, "portal_select_tenant", fake_select)
    tray = FakeTray({
        "portal_api_url": "http://portal.example:6681",
        "portal_username": "admin",
        "portal_password_enc": "enc:secret",
        "portal_token_enc": "",
        "portal_tenant_id": 8,
    })
    assert tray.ensure_portal_token() == "token-8"
    assert selected["tenant_id"] == 8
