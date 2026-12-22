# -*- coding: utf-8 -*-
"""门户 IAM 权限点接入：HCC 入口按主系统返回的有效权限判定。"""
from fastapi import HTTPException
import pytest

from server.portal_auth import PortalAuth


class DummyRequest:
    def __init__(self, token: str = "portal-token"):
        self.headers = {"Authorization": "Bearer " + token}
        self.cookies = {}


def make_auth(**kwargs):
    me = {
        "id": 100,
        "username": "zhongyuan",
        "display_name": "钟元",
        "roles": ["user", "人事"],
        "avatar_url": None,
    }
    return PortalAuth(
        api_url="http://portal.example/api",
        web_url="http://portal.example",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: me,
        iam_api_url="http://portal.example/api",
        **kwargs,
    )


def test_hcc_permission_allows_user_even_without_allowed_role():
    auth = make_auth(required_permissions={"hcc:app:access"})
    auth.fetch_permissions = lambda token: [
        "hcc:app:access", "portal:app:read",
    ]
    user = auth.user(DummyRequest())
    assert user["display_name"] == "钟元"
    assert user["permissions"] == ["hcc:app:access", "portal:app:read"]


def test_hcc_permission_denies_when_missing():
    auth = make_auth(required_permissions={"hcc:app:access"})
    auth.fetch_permissions = lambda token: ["portal:app:read"]
    with pytest.raises(HTTPException) as exc:
        auth.user(DummyRequest())
    assert exc.value.status_code == 403
    assert "hcc:app:access" in str(exc.value.detail)


def test_hcc_permission_endpoint_failure_falls_back_to_role():
    auth = make_auth(required_permissions={"hcc:app:access"})
    auth.allowed_roles = {"人事"}

    def broken(token):
        raise HTTPException(status_code=503, detail="IAM unavailable")

    auth.fetch_permissions = broken
    user = auth.user(DummyRequest())
    assert user["roles"] == ["user", "人事"]
    assert user["permissions"] == []


def test_hcc_permission_legacy_without_required_permissions_uses_roles():
    auth = PortalAuth(
        api_url="http://portal.example/api",
        web_url="http://portal.example",
        allowed_roles={"it"},
        me_provider=lambda token: {
            "id": 1, "username": "it-user", "roles": ["IT"],
        },
        iam_api_url="",
    )
    user = auth.user(DummyRequest())
    assert user["username"] == "it-user"
    assert user["permissions"] == []
