from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from hr_attendance_service.app import create_app
from hr_attendance_service.config import Settings
from hr_attendance_service.migrations import upgrade_database
from hr_attendance_service.models import AuditEvent


PERMISSIONS = ",".join(
    [
        "attendance:company:read",
        "attendance:company:manage",
        "attendance:connector:sync",
        "attendance:employee:read",
        "attendance:personnel-group:manage",
    ]
)


def _headers() -> dict[str, str]:
    return {
        "Authorization": "Bearer test-token",
        "x-portal-uid": "hr-user",
        "x-portal-tenant-id": "1",
        "x-portal-name": "HR User",
        "x-portal-permissions": PERMISSIONS,
        "x-allowed-company-ids": "C1",
    }


def _client(employee_query_token: str = "") -> TestClient:
    app = create_app(
        Settings(
            database_url="sqlite+pysqlite:///:memory:",
            service_token="test-token",
            connector_sync_enabled=False,
            employee_query_token=employee_query_token,
        )
    )
    with app.state.database.engine.begin() as connection:
        upgrade_database(connection)
    return TestClient(app)


def test_employee_profile_list_detail_and_update():
    with _client() as client:
        company = client.post(
            "/api/hr-attendance/companies",
            headers=_headers(),
            json={
                "company_id": "C1",
                "company_code": "C1",
                "company_name": "测试公司",
                "feishu_tenant_key": "tenant-1",
            },
        )
        assert company.status_code == 201
        seeded = client.post(
            "/api/hr-attendance/companies/C1/employees",
            headers=_headers(),
            json={
                "items": [
                    {
                        "attendance_employee_id": "open-1",
                        "employee_name": "张三",
                        "department_id": "od-dev",
                        "department_name": "开发设计组",
                        "open_id": "ou_test_1",
                        "union_id": "on_test_1",
                        "open_id_app_id": "cli_test",
                        "attendance_user_id": "user-1",
                        "in_attendance": True,
                        "shift_id": "shift-1",
                        "personnel_group_code": "OFFICE_A",
                        "status": "ACTIVE",
                    }
                ]
            },
        )
        assert seeded.status_code == 200

        listed = client.get(
            "/api/hr-attendance/companies/C1/employees",
            params={"query": "张三", "department_name": "亚马逊开发部"},
            headers=_headers(),
        )
        assert listed.status_code == 200
        assert listed.json()[0]["department_name"] == "亚马逊开发部"
        assert listed.json()[0]["open_id"] == "ou_test_1"
        assert listed.json()[0]["union_id"] == "on_test_1"
        assert listed.json()[0]["open_id_app_id"] == "cli_test"

        patched = client.patch(
            "/api/hr-attendance/companies/C1/employees/open-1/profile",
            headers=_headers(),
            json={
                "job_title": "开发主管",
                "gender": "女",
                "department_name": "AIGC视觉组",
                "employee_no": "E001",
            },
        )
        assert patched.status_code == 200
        payload = patched.json()
        assert payload["job_title"] == "开发主管"
        assert payload["gender"] == "female"
        assert payload["gender_label"] == "女"
        assert payload["department_name"] == "IT部"
        assert payload["employee_no"] == "E001"

        detail = client.get(
            "/api/hr-attendance/companies/C1/employees/open-1",
            headers=_headers(),
        )
        assert detail.status_code == 200
        assert detail.json()["employee"]["gender"] == "female"
        assert detail.json()["employee"]["job_title"] == "开发主管"
        assert detail.json()["employee"]["department_name"] == "IT部"
        assert detail.json()["employee"]["open_id"] == "ou_test_1"

        filtered = client.get(
            "/api/hr-attendance/companies/C1/employees",
            params={
                "query": "E001",
                "department_name": "IT部",
                "status": "ACTIVE",
            },
            headers=_headers(),
        )
        assert filtered.status_code == 200
        assert len(filtered.json()) == 1

        invalid = client.patch(
            "/api/hr-attendance/companies/C1/employees/open-1/profile",
            headers=_headers(),
            json={"gender": "invalid"},
        )
        assert invalid.status_code == 422

    with client.app.state.database.session_factory() as session:
        audit = session.scalar(
            select(AuditEvent).where(AuditEvent.action == "employee.profile.update")
        )
        assert audit is not None
        assert audit.detail["after"]["gender"] == "female"


def test_employee_detail_query_token_is_audited_without_exposing_token():
    query_token = "employee-query-secret"
    with _client(query_token) as client:
        company = client.post(
            "/api/hr-attendance/companies",
            headers=_headers(),
            json={
                "company_id": "C1",
                "company_code": "C1",
                "company_name": "测试公司",
                "feishu_tenant_key": "tenant-1",
            },
        )
        assert company.status_code == 201
        seeded = client.post(
            "/api/hr-attendance/companies/C1/employees",
            headers=_headers(),
            json={
                "items": [
                    {
                        "attendance_employee_id": "open-1",
                        "employee_name": "张三",
                        "department_id": "od-dev",
                        "department_name": "亚马逊开发部",
                        "open_id": "ou_test_1",
                        "union_id": "on_test_1",
                        "open_id_app_id": "cli_test",
                        "attendance_user_id": "user-1",
                        "in_attendance": True,
                        "shift_id": "shift-1",
                        "personnel_group_code": "OFFICE_A",
                        "status": "ACTIVE",
                    }
                ]
            },
        )
        assert seeded.status_code == 200

        found = client.get(
            "/api/hr-attendance/companies/C1/employees/open-1",
            params={"token": query_token},
        )
        assert found.status_code == 200
        assert found.json()["employee"]["employee_name"] == "张三"

        invalid = client.get(
            "/api/hr-attendance/companies/C1/employees/open-1",
            params={"token": "wrong-token"},
        )
        assert invalid.status_code == 401

        missing = client.get(
            "/api/hr-attendance/companies/C1/employees/missing",
            params={"token": query_token},
        )
        assert missing.status_code == 404

    with client.app.state.database.session_factory() as session:
        events = session.scalars(
            select(AuditEvent)
            .where(AuditEvent.event_kind == "REQUEST")
            .order_by(AuditEvent.created_at)
        ).all()
        lookup_events = [
            item
            for item in events
            if item.request_path
            and item.request_path.startswith(
                "/api/hr-attendance/companies/C1/employees/"
            )
        ]
        assert len(lookup_events) == 3

        success = next(item for item in lookup_events if item.status_code == 200)
        assert success.action == "employee.profile.query"
        assert success.portal_uid == "employee-query-token"
        assert success.operator_name == "员工资料查询Token"
        assert success.detail["authMode"] == "employee_query_token"
        assert success.detail["query"]["token"] == "[REDACTED]"
        assert query_token not in str(success.detail)

        invalid_event = next(
            item for item in lookup_events if item.status_code == 401
        )
        assert invalid_event.action == "api.failed"
        assert invalid_event.portal_uid == "employee-query-token"
        assert invalid_event.operator_name == "员工资料查询Token（无效）"
        assert invalid_event.detail["query"]["token"] == "[REDACTED]"
        assert "wrong-token" not in str(invalid_event.detail)

        missing_event = next(
            item for item in lookup_events if item.status_code == 404
        )
        assert missing_event.action == "api.failed"
        assert missing_event.portal_uid == "employee-query-token"
        assert missing_event.detail["query"]["token"] == "[REDACTED]"
        assert query_token not in str(missing_event.detail)
