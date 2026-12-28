"""审计权限点映射与默认角色边界测试。"""

from app.permissions import DEFAULT_TEMPLATE_PERMISSIONS, portal_permission_code
from app.services.permission_service import (
    apply_role_permission_fallbacks,
    required_api_permissions,
)


def test_audit_portal_permission_codes():
    assert portal_permission_code("page.audit") == "aiar:page_audit:read"
    assert portal_permission_code("func.audit.export") == "aiar:page_audit:export"


def test_audit_api_permissions():
    assert required_api_permissions("/api/v1/audit/page-view", "POST") is None
    assert required_api_permissions("/api/v1/audit/visitors", "GET") == {"page.audit"}
    assert required_api_permissions("/api/v1/audit/operations", "GET") == {"page.audit"}
    assert required_api_permissions(
        "/api/v1/audit/xiaohui-usage/events", "GET",
    ) == {"page.audit"}
    assert required_api_permissions(
        "/api/v1/audit/export", "GET",
    ) == {"func.audit.export"}


def test_audit_defaults_only_admin_until_portal_role_assignment():
    assert "page.audit" in DEFAULT_TEMPLATE_PERMISSIONS["admin"]
    assert "func.audit.export" in DEFAULT_TEMPLATE_PERMISSIONS["admin"]
    for level in ("viewer", "data_ops", "operator", "guest"):
        assert "page.audit" not in DEFAULT_TEMPLATE_PERMISSIONS[level]

    admin = apply_role_permission_fallbacks(set(), "admin")
    operator = apply_role_permission_fallbacks(set(), "operator")
    assert {"page.audit", "func.audit.export"} <= admin
    assert "page.audit" not in operator


def test_inventory_status_accessible_to_inventory_facing_pages():
    required = required_api_permissions("/api/v1/ops/inventory-status", "GET")
    assert {
        "page.dashboard", "page.board", "page.products",
        "page.calculation", "page.inventory", "page.advance_add",
    } <= required
