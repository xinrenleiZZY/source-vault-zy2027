from __future__ import annotations

import logging
import re
from time import perf_counter
from urllib.parse import unquote
from uuid import uuid4

from fastapi import Request

from .db import Database
from .models import AuditEvent


logger = logging.getLogger(__name__)

API_PREFIXES = ("/api/hr-attendance", "/api/hr/v1")
IGNORED_PATHS = {
    "/api/hr-attendance/health",
    "/api/hr-attendance/meta",
    "/api/hr/v1/navigation",
    "/api/hr/v1/meta/modules",
    "/api/hr/v1/attendance/worktime/sheet-definitions",
}
SENSITIVE_QUERY_KEYS = {
    "token",
    "access_token",
    "api_token",
    "password",
    "secret",
    "tenant_ticket",
}
EMPLOYEE_DETAIL_PATH = re.compile(
    r"^/api/hr-attendance/companies/[^/]+/employees/[^/]+$"
)


def request_ip(request: Request) -> tuple[str | None, str, str]:
    forwarded_for = request.headers.get("x-forwarded-for", "").strip()
    real_ip = request.headers.get("x-real-ip", "").strip()
    remote_address = request.client.host if request.client else ""
    if forwarded_for:
        candidates = [item.strip() for item in forwarded_for.split(",")]
        return next((item for item in candidates if item), None), forwarded_for, remote_address
    if real_ip:
        return real_ip, forwarded_for, remote_address
    return remote_address or None, forwarded_for, remote_address


def request_company_id(request: Request) -> str:
    query_company = request.query_params.get("company_id", "").strip()
    if query_company:
        return query_company
    path_match = re.search(r"/companies/([^/]+)", request.url.path)
    if path_match:
        return path_match.group(1)
    return "GLOBAL"


def request_action(method: str, status_code: int, path: str = "") -> str:
    if status_code >= 400:
        return "api.failed"
    if method.upper() == "GET" and EMPLOYEE_DETAIL_PATH.match(path):
        return "employee.profile.query"
    if "/attendance/worktime/" in path and path.endswith("/preview"):
        return "worktime.calculate"
    if "/attendance/worktime/" in path and path.endswith("/export"):
        return "worktime.export"
    return {
        "GET": "api.read",
        "POST": "api.create",
        "PUT": "api.update",
        "PATCH": "api.update",
        "DELETE": "api.delete",
    }.get(method.upper(), "api.request")


def redact_query_params(params) -> dict[str, str]:
    return {
        key: (
            "[REDACTED]"
            if key.strip().lower() in SENSITIVE_QUERY_KEYS
            else value
        )
        for key, value in params.items()
    }


def _persist(
    database: Database,
    *,
    company_id: str,
    portal_tenant_id: str,
    portal_uid: str,
    operator_name: str,
    action: str,
    method: str,
    path: str,
    status_code: int,
    ip_address: str | None,
    duration_ms: int,
    request_id: str,
    detail: dict,
) -> None:
    with database.session_factory() as session:
        session.add(
            AuditEvent(
                audit_id=str(uuid4()),
                company_id=company_id[:64],
                portal_tenant_id=(portal_tenant_id or "0")[:64],
                portal_uid=(portal_uid or "anonymous")[:64],
                operator_name=operator_name[:200],
                action=action,
                event_kind="REQUEST",
                object_type="http_request",
                object_id=path[:128],
                http_method=method[:16],
                request_path=path[:500],
                status_code=status_code,
                ip_address=(ip_address or "")[:128] or None,
                duration_ms=duration_ms,
                detail=detail,
                request_id=request_id[:120],
            )
        )
        session.commit()


async def audit_http_request(request: Request, call_next):
    path = request.url.path
    if not any(path.startswith(prefix) for prefix in API_PREFIXES) or path in IGNORED_PATHS:
        return await call_next(request)

    started = perf_counter()
    request_id = request.headers.get("x-request-id", "").strip() or str(uuid4())
    ip_address, forwarded_for, remote_address = request_ip(request)
    header_portal_uid = request.headers.get("x-portal-uid", "").strip()
    header_portal_tenant_id = request.headers.get("x-portal-tenant-id", "").strip()
    header_operator_name = unquote(
        request.headers.get("x-portal-name", header_portal_uid or "anonymous")
    )
    company_id = request_company_id(request)
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers.setdefault("x-request-id", request_id)
    finally:
        duration_ms = round((perf_counter() - started) * 1000)
        portal_uid = (
            str(getattr(request.state, "audit_portal_uid", "") or "").strip()
            or header_portal_uid
        )
        portal_tenant_id = (
            str(
                getattr(request.state, "audit_portal_tenant_id", "") or ""
            ).strip()
            or header_portal_tenant_id
        )
        operator_name = (
            str(getattr(request.state, "audit_operator_name", "") or "").strip()
            or header_operator_name
        )
        auth_mode = str(getattr(request.state, "audit_auth_mode", "") or "").strip()
        detail = {
            "method": request.method,
            "path": path,
            "query": redact_query_params(request.query_params),
            "statusCode": status_code,
            "durationMs": duration_ms,
            "userAgent": request.headers.get("user-agent"),
            "forwardedFor": forwarded_for,
            "remoteAddress": remote_address,
            "ipSource": (
                "forwarded"
                if forwarded_for or request.headers.get("x-real-ip")
                else "socket"
            ),
        }
        if auth_mode:
            detail["authMode"] = auth_mode
        try:
            _persist(
                request.app.state.database,
                company_id=company_id,
                portal_tenant_id=portal_tenant_id,
                portal_uid=portal_uid,
                operator_name=operator_name,
                action=request_action(request.method, status_code, path),
                method=request.method,
                path=path,
                status_code=status_code,
                ip_address=ip_address,
                duration_ms=duration_ms,
                request_id=request_id,
                detail=detail,
            )
        except Exception:
            logger.exception("failed to persist request audit event")
    return response
