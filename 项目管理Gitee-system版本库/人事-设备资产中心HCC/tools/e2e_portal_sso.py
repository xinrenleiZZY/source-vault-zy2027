# -*- coding: utf-8 -*-
"""Real enterprise-portal SSO smoke test for the local HCC service."""
from __future__ import annotations

import os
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
HCC_BASE = "http://192.168.0.193:7700"


def env_values() -> dict[str, str]:
    values = {}
    for line in PORTAL_ENV.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def main():
    values = env_values()
    username = os.environ.get("HCC_PORTAL_TEST_USERNAME", "admin")
    password = os.environ.get(
        "HCC_PORTAL_TEST_PASSWORD", values.get("ADMIN_DEFAULT_PASSWORD", "")
    )
    callback = HCC_BASE + "/api/auth/sso/callback"
    response = requests.post(
        PORTAL_API + "/api/auth/login?redirect=" + quote(callback, safe=""),
        json={"username": username, "password": password},
        timeout=15,
    )
    response.raise_for_status()
    code = response.json().get("sso_code")
    if not code:
        raise RuntimeError("Portal did not issue an SSO code")

    session = requests.Session()
    callback_response = session.get(
        callback,
        params={"code": code, "path": "/"},
        allow_redirects=False,
        timeout=15,
    )
    if callback_response.status_code != 302:
        raise RuntimeError("SSO callback failed: HTTP %s" % callback_response.status_code)
    if "hcc_portal_token" not in session.cookies:
        raise RuntimeError("HCC portal session cookie was not issued")

    me = session.get(HCC_BASE + "/api/auth/me", timeout=15)
    me.raise_for_status()
    user = me.json()
    overview = session.get(HCC_BASE + "/api/overview", timeout=15)
    overview.raise_for_status()
    denied = requests.get(HCC_BASE + "/api/overview", timeout=15)
    if denied.status_code != 401:
        raise RuntimeError("Anonymous HCC API request should return 401")

    print(
        "SSO verified: user=%s roles=%s total=%s anonymous=%s"
        % (
            user.get("username"),
            ",".join(user.get("roles") or []),
            overview.json().get("total"),
            denied.status_code,
        )
    )


if __name__ == "__main__":
    main()
