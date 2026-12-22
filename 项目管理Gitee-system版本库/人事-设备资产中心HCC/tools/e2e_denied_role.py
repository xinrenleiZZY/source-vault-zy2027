# -*- coding: utf-8 -*-
"""Verify that a portal user without an HCC role is rejected, then remove the test user."""
from __future__ import annotations

import secrets
from pathlib import Path
from urllib.parse import quote

import requests


ROOT = Path(__file__).resolve().parents[1]
PORTAL_ENV = (
    ROOT.parents[1]
    / "系统风格统一"
    / "应用门户系统"
    / "应用门户系统"
    / "saas_jx_system"
    / ".env"
)
PORTAL_API = "http://192.168.40.194:6681"
HCC_CALLBACK = "http://192.168.0.193:7700/api/auth/sso/callback"


def env_values() -> dict[str, str]:
    values = {}
    for line in PORTAL_ENV.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def main():
    values = env_values()
    admin_login = requests.post(
        PORTAL_API + "/api/auth/login",
        json={
            "username": "admin",
            "password": values.get("ADMIN_DEFAULT_PASSWORD", ""),
        },
        timeout=15,
    )
    admin_login.raise_for_status()
    admin_headers = {
        "Authorization": "Bearer " + admin_login.json()["access_token"]
    }
    username = "hcc_deny_" + secrets.token_hex(4)
    password = "HccTmp9" + secrets.token_hex(2)
    created = requests.post(
        PORTAL_API + "/api/users",
        headers=admin_headers,
        json={
            "username": username,
            "password": password,
            "display_name": "HCC拒绝验证",
            "role_ids": [2],
            "enabled": True,
        },
        timeout=15,
    )
    created.raise_for_status()
    user_id = created.json()["id"]
    try:
        user_login = requests.post(
            PORTAL_API + "/api/auth/login?redirect=" + quote(HCC_CALLBACK, safe=""),
            json={"username": username, "password": password},
            timeout=15,
        )
        user_login.raise_for_status()
        callback = requests.get(
            HCC_CALLBACK,
            params={"code": user_login.json()["sso_code"], "path": "/"},
            allow_redirects=False,
            timeout=15,
        )
        if callback.status_code != 403:
            raise RuntimeError(
                "Expected HTTP 403 for a user without an HCC role, got %s"
                % callback.status_code
            )
        print("Role rejection verified: portal user role=user, HCC HTTP=403")
    finally:
        requests.delete(
            PORTAL_API + "/api/users/" + str(user_id),
            headers=admin_headers,
            timeout=15,
        )


if __name__ == "__main__":
    main()
