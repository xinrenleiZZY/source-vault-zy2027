from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from hr_attendance_service.app import create_app
from hr_attendance_service.config import Settings


def _client() -> TestClient:
    app = create_app(
        Settings(
            database_url="sqlite+pysqlite:///:memory:",
            service_token="test-service-token",
            connector_sync_enabled=False,
        )
    )
    return TestClient(app)


def _headers() -> dict[str, str]:
    return {
        "Authorization": "Bearer test-service-token",
        "x-portal-uid": "tester",
        "x-portal-tenant-id": "tenant",
        "x-portal-name": "tester",
        "x-portal-permissions": "*",
        "x-allowed-company-ids": "*",
        "x-allowed-department-ids": "*",
    }


def test_hr_system_module_catalog_and_recruitment_reservation():
    with _client() as client:
        modules = client.get("/api/hr/v1/meta/modules", headers=_headers())
        assert modules.status_code == 200
        payload = modules.json()
        assert payload["product_name"] == "人事系统"
        assert [item["id"] for item in payload["modules"]] == [
            "workbench",
            "employees",
            "attendance",
            "recruitment",
            "reports",
            "system",
        ]
        recruitment = next(
            item for item in payload["modules"] if item["id"] == "recruitment"
        )
        assert recruitment["enabled"] is False

        status = client.get(
            "/api/hr/v1/recruitment/status",
            headers=_headers(),
        )
        assert status.status_code == 200
        assert status.json()["code"] == "MODULE_NOT_ENABLED"


def test_worktime_routes_exist_in_old_and_new_namespaces():
    with _client() as client:
        paths = {route.path for route in client.app.routes}
        assert (
            "/api/hr-attendance/worktime/companies/{company_id}/preview"
            in paths
        )
        assert (
            "/api/hr/v1/attendance/worktime/companies/{company_id}/preview"
            in paths
        )
        assert "/api/hr-attendance/employee-attendance" in paths
        assert "/api/hr/v1/attendance/employee-attendance" in paths


def test_navigation_is_served_from_backend_with_confirmed_structure():
    with _client() as client:
        response = client.get("/api/hr/v1/navigation", headers=_headers())
        assert response.status_code == 200
        payload = response.json()
        assert [item["label"] for item in payload["direct_links"]] == ["工作台"]
        groups = {item["id"]: item for item in payload["groups"]}
        assert list(groups) == [
            "employees",
            "attendance",
            "recruitment",
            "reports",
            "system",
        ]
        assert groups["employees"]["label"] == "员工中心"
        assert [item["label"] for item in groups["employees"]["links"]] == [
            "员工信息",
            "员工考勤表",
        ]
        attendance_table = next(
            item
            for item in groups["employees"]["links"]
            if item["key"] == "employee.attendance-table"
        )
        assert attendance_table["href"] == "/hr/employee-attendance"
        assert groups["attendance"]["label"] == "考勤中心"
        assert groups["attendance"].get("sections", []) == []
        attendance_links = groups["attendance"]["links"]
        assert [item["label"] for item in attendance_links] == [
            "排班日历",
            "排班设置",
            "考勤与班次",
            "月度工时",
            "节假日与特殊日期",
            "考勤日志",
        ]
        worktime = next(link for link in attendance_links if link["key"] == "worktime.monthly")
        assert worktime["label"] == "月度工时"
        assert attendance_links[-1]["href"] == "/hr/attendance/logs"
        assert [item["label"] for item in groups["recruitment"]["links"]] == [
            "招聘需求",
            "招聘职位",
            "候选人管理",
            "面试管理",
            "Offer管理",
            "入职办理",
        ]
        assert all(item["disabled"] for item in groups["recruitment"]["links"])
        assert groups["system"].get("sections", []) == []
        assert [item["label"] for item in groups["system"]["links"]] == [
            "公司管理",
            "飞书连接",
            "系统参数",
            "授权范围",
            "审计日志",
            "接口日志",
        ]
        system_labels = {item["label"] for item in groups["system"]["links"]}
        assert "数据字典" not in system_labels
        assert "同步任务" not in system_labels
        assert "工时计算任务" not in system_labels
        assert "导出任务" not in system_labels
        shell = Path("web/src/components/AppShell.tsx").read_text(encoding="utf-8")
        assert "HR_NAV_GROUPS" not in shell
        assert "/api/hr/v1/navigation" in shell
        assert "HR ATTENDANCE PLATFORM" not in shell


def test_employee_attendance_navigation_uses_dedicated_permission():
    with _client() as client:
        employee_headers = _headers()
        employee_headers["x-portal-permissions"] = "attendance:employee:read"
        employee_nav = client.get(
            "/api/hr/v1/navigation",
            headers=employee_headers,
        ).json()
        employee_group = next(
            item for item in employee_nav["groups"] if item["id"] == "employees"
        )
        assert [item["label"] for item in employee_group["links"]] == [
            "员工信息"
        ]

        attendance_headers = _headers()
        attendance_headers["x-portal-permissions"] = (
            "attendance:employee-attendance:read"
        )
        attendance_nav = client.get(
            "/api/hr/v1/navigation",
            headers=attendance_headers,
        ).json()
        attendance_group = next(
            item
            for item in attendance_nav["groups"]
            if item["id"] == "employees"
        )
        assert [item["label"] for item in attendance_group["links"]] == [
            "员工考勤表"
        ]
