from __future__ import annotations

import hmac
from dataclasses import dataclass
from urllib.parse import unquote
from uuid import uuid4

from fastapi import HTTPException, Query, Request, status


@dataclass(frozen=True, slots=True)
class Principal:
    portal_uid: str
    portal_tenant_id: str
    display_name: str
    permissions: frozenset[str]
    allowed_company_ids: frozenset[str]
    allowed_department_ids: frozenset[str]
    include_self: bool
    request_id: str | None

    def has_permission(self, permission: str) -> bool:
        return "*" in self.permissions or permission in self.permissions

    def can_access_company(self, company_id: str) -> bool:
        return "*" in self.allowed_company_ids or company_id in self.allowed_company_ids


def _split_header(value: str | None) -> frozenset[str]:
    if not value:
        return frozenset()
    return frozenset(item.strip() for item in value.split(",") if item.strip())


def get_principal(request: Request) -> Principal:
    settings = request.app.state.settings
    authorization = request.headers.get("authorization", "")
    if settings.service_token:
        expected = f"Bearer {settings.service_token}"
        if not hmac.compare_digest(authorization, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="service authentication failed",
            )

    portal_uid = request.headers.get("x-portal-uid", "").strip()
    portal_tenant_id = request.headers.get("x-portal-tenant-id", "").strip()
    if not portal_uid or not portal_tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="trusted portal identity is missing",
        )

    return Principal(
        portal_uid=portal_uid,
        portal_tenant_id=portal_tenant_id,
        display_name=unquote(request.headers.get("x-portal-name", portal_uid)),
        permissions=_split_header(request.headers.get("x-portal-permissions")),
        allowed_company_ids=_split_header(request.headers.get("x-allowed-company-ids")),
        allowed_department_ids=_split_header(
            request.headers.get("x-allowed-department-ids")
        ),
        include_self=request.headers.get("x-portal-include-self", "").lower()
        in {"1", "true", "yes"},
        request_id=request.headers.get("x-request-id"),
    )


def get_employee_detail_principal(
    request: Request,
    token: str | None = Query(
        default=None,
        description="员工资料接口专用查询 Token；提供后无需门户登录态。",
    ),
) -> Principal:
    if token is None:
        return get_principal(request)

    request.state.audit_auth_mode = "employee_query_token"
    request.state.audit_portal_uid = "employee-query-token"
    request.state.audit_portal_tenant_id = "api-token"
    request.state.audit_operator_name = "员工资料查询Token"
    expected = str(
        getattr(request.app.state.settings, "employee_query_token", "") or ""
    ).strip()
    if not expected or not hmac.compare_digest(token, expected):
        request.state.audit_operator_name = "员工资料查询Token（无效）"
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="员工资料查询Token无效",
        )
    return Principal(
        portal_uid="employee-query-token",
        portal_tenant_id="api-token",
        display_name="员工资料查询Token",
        permissions=frozenset({"attendance:employee:read"}),
        allowed_company_ids=frozenset({"*"}),
        allowed_department_ids=frozenset(),
        include_self=False,
        request_id=request.headers.get("x-request-id") or f"employee-token-{uuid4()}",
    )


def require_permission(principal: Principal, permission: str) -> None:
    if not principal.has_permission(permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"missing permission: {permission}",
        )


def require_company(principal: Principal, company_id: str) -> None:
    if not principal.can_access_company(company_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="company is outside the authorized data scope",
        )
