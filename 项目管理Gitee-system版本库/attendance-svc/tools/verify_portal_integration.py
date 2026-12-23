from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests


ROOT = Path(__file__).resolve().parents[1]
PORTAL_ENV = Path(
    os.getenv(
        "PORTAL_ENV_FILE",
        r"E:\ZY2026\系统风格统一\应用门户系统\应用门户系统\saas_jx_system\.env",
    )
)
PORTAL_API = os.getenv("PORTAL_API_URL", "http://192.168.40.194:6681").rstrip("/")
ATTENDANCE_BASE = os.getenv(
    "ATTENDANCE_PUBLIC_BASE_URL",
    "http://192.168.0.193:7800",
).rstrip("/")
PORTAL_USERNAME = os.getenv("PORTAL_TEST_USERNAME", "admin")
PORTAL_TENANT_CODE = os.getenv("PORTAL_TEST_TENANT_CODE", "hzxjt")


def portal_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in PORTAL_ENV.read_text(encoding="utf-8-sig").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def portal_token(session: requests.Session) -> str:
    password = os.getenv("PORTAL_TEST_PASSWORD") or portal_env().get(
        "ADMIN_DEFAULT_PASSWORD",
        "",
    )
    response = session.post(
        f"{PORTAL_API}/api/auth/login",
        json={"username": PORTAL_USERNAME, "password": password},
        timeout=20,
    )
    response.raise_for_status()
    result = response.json()
    if result.get("requires_tenant_selection"):
        tenant = next(
            (
                item
                for item in result.get("tenants") or []
                if item.get("tenant_code") == PORTAL_TENANT_CODE
            ),
            None,
        )
        if tenant is None:
            raise RuntimeError(f"门户账号没有租户 {PORTAL_TENANT_CODE}")
        response = session.post(
            f"{PORTAL_API}/api/auth/select-tenant",
            params={
                "ticket": result.get("tenant_ticket"),
                "tenant_id": tenant["tenant_id"],
            },
            timeout=20,
        )
        response.raise_for_status()
        result = response.json()
    token = str(result.get("access_token") or "")
    if not token:
        raise RuntimeError("门户登录未返回 access token")
    return token


def jwt_expires_at(token: str) -> int:
    payload = token.split(".")[1]
    padding = "=" * (-len(payload) % 4)
    claims = json.loads(
        base64.urlsafe_b64decode(payload + padding).decode("utf-8")
    )
    return int(claims["exp"])


def main() -> None:
    callback = f"{ATTENDANCE_BASE}/api/auth/sso/callback"
    app = requests.Session()
    redirect = app.get(
        f"{ATTENDANCE_BASE}/api/auth/sso-redirect",
        params={"path": "/"},
        allow_redirects=False,
        timeout=15,
    )
    if redirect.status_code != 307:
        raise RuntimeError(f"SSO redirect returned HTTP {redirect.status_code}")
    state = app.cookies.get("attendance_sso_state")
    if not state:
        raise RuntimeError("SSO redirect did not set state cookie")
    if len(state) < 43:
        raise RuntimeError("SSO state 长度不足 32 字节")
    redirect_set_cookie = redirect.headers.get("set-cookie", "").lower()
    if "httponly" not in redirect_set_cookie or "samesite=lax" not in redirect_set_cookie:
        raise RuntimeError("SSO state Cookie 安全属性不完整")
    if "path=/api/auth" not in redirect_set_cookie.replace(" ", ""):
        raise RuntimeError("SSO state Cookie 的 Path 不在 /api/auth")
    portal_redirect = redirect.headers.get("location", "")
    parsed = urlparse(portal_redirect)
    if parsed.path != "/login":
        raise RuntimeError("SSO redirect did not enter portal login")
    inner_redirect = parse_qs(parsed.query).get("redirect", [""])[0]
    inner = urlparse(inner_redirect)
    if (
        f"{inner.scheme}://{inner.netloc}" != ATTENDANCE_BASE
        or inner.path != "/api/auth/sso/callback"
    ):
        raise RuntimeError("SSO redirect did not carry attendance callback")

    portal = requests.Session()
    token = portal_token(portal)
    portal_headers = {"Authorization": f"Bearer {token}"}
    apps_response = portal.get(
        f"{PORTAL_API}/api/apps/all",
        headers=portal_headers,
        timeout=20,
    )
    apps_response.raise_for_status()
    attendance_app = next(
        (
            item
            for item in apps_response.json()
            if item.get("app_code") == "attendance"
        ),
        None,
    )
    if attendance_app is None or attendance_app.get("url", "").rstrip("/") != ATTENDANCE_BASE:
        raise RuntimeError("门户 attendance 应用注册或 URL 不正确")
    if 69 not in (attendance_app.get("iam_role_ids") or []):
        raise RuntimeError("门户 attendance 应用未对 position_hr 角色开放")
    if 87 in (attendance_app.get("iam_role_ids") or []):
        raise RuntimeError("无关的 app_vm_gm 角色仍可访问 attendance 应用")

    permissions_response = portal.get(
        f"{PORTAL_API}/api/v1/iam/permissions",
        headers=portal_headers,
        timeout=20,
    )
    permissions_response.raise_for_status()
    attendance_permissions = [
        item
        for item in permissions_response.json()
        if str(item.get("code", "")).startswith("attendance:")
    ]
    if len(attendance_permissions) < 35:
        raise RuntimeError("门户 attendance 权限点未完整导入")
    attendance_codes = {
        str(item.get("code", "")) for item in attendance_permissions
    }
    required_new_permissions = {
        "attendance:employee-attendance:read",
        "attendance:worktime:view",
        "attendance:worktime:run",
        "attendance:worktime:export",
        "attendance:settings:manage",
    }
    missing_permissions = required_new_permissions - attendance_codes
    if missing_permissions:
        raise RuntimeError(
            "门户缺少新增 attendance 权限点："
            + ", ".join(sorted(missing_permissions))
        )
    attendance_permission_ids = {
        int(item["id"]) for item in attendance_permissions
    }
    permission_codes_by_id = {
        int(item["id"]): str(item.get("code", ""))
        for item in permissions_response.json()
    }
    role_permissions_response = portal.get(
        f"{PORTAL_API}/api/v1/iam/roles/69/permissions",
        headers=portal_headers,
        timeout=20,
    )
    role_permissions_response.raise_for_status()
    role_permission_ids = {int(item) for item in role_permissions_response.json()}
    if not attendance_permission_ids.issubset(role_permission_ids):
        raise RuntimeError("position_hr 角色缺少 attendance 权限")
    role_scopes_response = portal.get(
        f"{PORTAL_API}/api/v1/iam/roles/69/data-scopes",
        headers=portal_headers,
        timeout=20,
    )
    role_scopes_response.raise_for_status()
    schedule_scope = next(
        (
            item
            for item in role_scopes_response.json()
            if item.get("resource_code") == "attendance:schedule"
        ),
        None,
    )
    if not schedule_scope or schedule_scope.get("scope_type") != "tenant":
        raise RuntimeError("position_hr 的 attendance:schedule 数据范围不是 tenant")
    for read_only_role_id in (3, 16):
        read_only_permissions = portal.get(
            f"{PORTAL_API}/api/v1/iam/roles/{read_only_role_id}/permissions",
            headers=portal_headers,
            timeout=20,
        )
        read_only_permissions.raise_for_status()
        read_only_ids = {
            int(item) for item in read_only_permissions.json()
        }
        read_only_attendance_ids = attendance_permission_ids.intersection(
            read_only_ids
        )
        if len(read_only_attendance_ids) < 16:
            raise RuntimeError(
                f"只读角色 {read_only_role_id} 缺少考勤权限"
            )
        read_only_codes = {
            permission_codes_by_id.get(permission_id, "")
            for permission_id in read_only_ids
        }
        if not {
            "attendance:employee-attendance:read",
            "attendance:worktime:view",
        }.issubset(read_only_codes):
            raise RuntimeError(
                f"只读角色 {read_only_role_id} 缺少新增考勤只读权限"
            )
        read_only_scopes = portal.get(
            f"{PORTAL_API}/api/v1/iam/roles/{read_only_role_id}/data-scopes",
            headers=portal_headers,
            timeout=20,
        )
        read_only_scopes.raise_for_status()
        scope = next(
            (
                item
                for item in read_only_scopes.json()
                if item.get("resource_code") == "attendance:schedule"
            ),
            None,
        )
        if not scope or scope.get("scope_type") != "tenant":
            raise RuntimeError(
                f"只读角色 {read_only_role_id} 的考勤数据范围不正确"
            )

    issued = portal.post(
        f"{PORTAL_API}/api/auth/sso-authorize",
        headers=portal_headers,
        json={"redirect": callback},
        timeout=20,
    )
    issued.raise_for_status()
    code = str(issued.json().get("sso_code") or "")
    if not code:
        raise RuntimeError("门户未签发 SSO code")

    completed = app.get(
        callback,
        params={"code": code, "path": "/", "state": state},
        allow_redirects=False,
        timeout=20,
    )
    if completed.status_code not in {302, 303, 307, 308}:
        detail = completed.text[:500]
        raise RuntimeError(
            f"SSO callback returned HTTP {completed.status_code}: {detail}"
        )
    if not app.cookies.get("attendance_portal_token"):
        raise RuntimeError("考勤系统未写入门户会话 Cookie")
    app_token = app.cookies.get("attendance_portal_token")
    token_remaining = jwt_expires_at(app_token) - int(time.time())
    set_cookie = completed.headers.get("set-cookie", "")
    max_age_marker = "Max-Age="
    if max_age_marker in set_cookie:
        max_age = int(
            set_cookie.split(max_age_marker, 1)[1].split(";", 1)[0]
        )
        if max_age > token_remaining + 2:
            raise RuntimeError("外部应用 Cookie 有效期超过 JWT exp")

    me_response = app.get(f"{ATTENDANCE_BASE}/api/auth/me", timeout=20)
    me_response.raise_for_status()
    me = me_response.json()
    if not me.get("expires_at") or not me.get("session_id"):
        raise RuntimeError("当前用户缺少 JWT 有效期或门户会话 ID")

    old_app_token = app.cookies.get("attendance_portal_token")
    renew_response = app.post(
        f"{ATTENDANCE_BASE}/api/auth/renew",
        headers={"Origin": ATTENDANCE_BASE},
        timeout=30,
    )
    if not renew_response.ok:
        raise RuntimeError(
            f"登录续期失败：HTTP {renew_response.status_code} "
            f"{renew_response.text[:500]}"
        )
    renewed = renew_response.json()
    new_app_token = app.cookies.get("attendance_portal_token")
    if not renewed.get("ok") or not new_app_token:
        raise RuntimeError("登录续期未返回新 Cookie")
    if new_app_token == old_app_token:
        raise RuntimeError("登录续期没有轮换外部应用 JWT")
    renewed_me = app.get(
        f"{ATTENDANCE_BASE}/api/auth/me",
        timeout=20,
    )
    renewed_me.raise_for_status()
    if renewed_me.json().get("uid") != me.get("uid"):
        raise RuntimeError("登录续期后用户身份发生变化")
    companies_response = app.get(
        f"{ATTENDANCE_BASE}/api/hr-attendance/companies",
        timeout=20,
    )
    companies_response.raise_for_status()
    companies = companies_response.json()
    if not any(item.get("company_id") == "C_HUANRONG" for item in companies):
        raise RuntimeError("正式门户用户未映射到桓荣公司数据域")

    all_employees_response = app.get(
        f"{ATTENDANCE_BASE}/api/hr-attendance/companies/C_HUANRONG/employees",
        timeout=20,
    )
    all_employees_response.raise_for_status()
    all_employees = all_employees_response.json()
    attendance_response = app.get(
        f"{ATTENDANCE_BASE}/api/hr-attendance/companies/C_HUANRONG/employees",
        params={"in_attendance_only": "true"},
        timeout=20,
    )
    attendance_response.raise_for_status()
    attendance_employees = attendance_response.json()
    attendance_ids = {
        item["attendance_employee_id"] for item in attendance_employees
    }
    outside_employees = [
        item for item in all_employees if not item.get("in_attendance")
    ]
    if any(item.get("attendance_group_id") is not None for item in outside_employees):
        raise RuntimeError("未参与考勤人员仍保留考勤组")
    schedules_response = app.get(
        f"{ATTENDANCE_BASE}/api/hr-attendance/schedules",
        params={"company_id": "C_HUANRONG", "month": "2026-12"},
        timeout=20,
    )
    schedules_response.raise_for_status()
    schedules = schedules_response.json()
    scheduled_ids = {
        item["attendance_employee_id"] for item in schedules
    }
    if not scheduled_ids.issubset(attendance_ids):
        raise RuntimeError("排班结果包含未参与考勤人员")

    anonymous = requests.get(
        f"{ATTENDANCE_BASE}/api/hr-attendance/companies",
        timeout=15,
    )
    if anonymous.status_code != 401:
        raise RuntimeError(
            f"匿名访问应返回 401，实际为 {anonymous.status_code}"
        )

    print(
        {
            "sso": "ok",
            "user": me.get("display_name"),
            "jwt_expires_at": me.get("expires_at"),
            "session_claims": bool(me.get("session_id")),
            "token_renewed": new_app_token != old_app_token,
            "tenant_id": me.get("tenant_id"),
            "permissions": len(me.get("permissions") or []),
            "attendance_permissions": len(attendance_permissions),
            "hr_role_permissions": len(
                attendance_permission_ids.intersection(role_permission_ids)
            ),
            "data_scope": me.get("data_scope"),
            "companies": [item.get("company_id") for item in companies],
            "roster_count": len(all_employees),
            "attendance_member_count": len(attendance_employees),
            "outside_attendance_count": len(outside_employees),
            "scheduled_employee_count": len(scheduled_ids),
            "schedule_row_count": len(schedules),
            "anonymous_status": anonymous.status_code,
        }
    )


if __name__ == "__main__":
    main()
