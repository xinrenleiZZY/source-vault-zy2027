from __future__ import annotations

import os
import threading
from io import BytesIO
from types import SimpleNamespace

import pytest
from feishu_api.attendance_endpoints import FeishuScheduleNotEffectiveError
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import hr_attendance_service.api as attendance_api
from hr_attendance_service.app import create_app
from hr_attendance_service.config import Settings
from hr_attendance_service.feishu_sync import SyncResult
from hr_attendance_service.feishu_write_errors import explain_schedule_write_error
from hr_attendance_service.holidays import holiday_items
from hr_attendance_service.migrations import upgrade_database
from hr_attendance_service.models import (
    AttendanceGroupShiftSnapshot,
    FeishuConnector,
    ScheduleApprover,
)
from hr_attendance_service.rolling_scheduler import run_rolling_schedule


ALL_PERMISSIONS = ",".join(
    [
        "attendance:company:read",
        "attendance:company:manage",
        "attendance:connector:read",
        "attendance:connector:manage",
        "attendance:connector:sync",
        "attendance:group:read",
        "attendance:employee:read",
        "attendance:personnel-group:manage",
        "attendance:shift:read",
        "attendance:rule:read",
        "attendance:rule:create",
        "attendance:binding:read",
        "attendance:binding:manage",
        "attendance:calendar:manage",
        "attendance:calendar:read",
        "attendance:schedule:read",
        "attendance:schedule:generate",
        "attendance:schedule:export",
        "attendance:adjustment:create",
        "attendance:adjustment:read",
        "attendance:adjustment:approve",
        "attendance:overview:read",
        "attendance:audit:read",
        "attendance:settings:manage",
    ]
)


def headers(company_ids: str = "C1") -> dict[str, str]:
    return {
        "Authorization": "Bearer test-token",
        "X-Portal-Uid": "1001",
        "X-Portal-Tenant-Id": "1",
        "X-Portal-Name": "Test HR",
        "X-Portal-Permissions": ALL_PERMISSIONS,
        "X-Allowed-Company-Ids": company_ids,
        "X-Request-Id": "req-test-1",
        "X-Forwarded-For": "203.0.113.10, 10.0.0.2",
    }


def build_client(*, schedule_write_enabled: bool = False) -> TestClient:
    app = create_app(
        Settings(
            database_url="sqlite+pysqlite:///:memory:",
            service_token="test-token",
            feishu_schedule_write_enabled=schedule_write_enabled,
        )
    )
    with app.state.database.engine.begin() as connection:
        upgrade_database(connection)
    return TestClient(app)


def seed_company(client: TestClient, company_id: str = "C1") -> None:
    response = client.post(
        "/api/hr-attendance/companies",
        headers=headers(company_id),
        json={
            "company_id": company_id,
            "company_code": company_id.lower(),
            "company_name": f"Company {company_id}",
            "feishu_tenant_key": f"tenant-{company_id}",
        },
    )
    assert response.status_code == 201


def seed_single_employee_schedule(client: TestClient) -> None:
    seed_company(client)
    assert client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={
            "items": [
                {"attendance_group_id": "office", "group_name": "办公室考勤"}
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={
            "items": [
                {
                    "shift_id": "A",
                    "shift_name": "A班",
                    "rules": {
                        "punch_time_rule": [
                            {"on_time": "08:45", "off_time": "18:00"}
                        ],
                        "rest_time_rule": [
                            {
                                "rest_begin_time": "12:00",
                                "rest_end_time": "13:30",
                            }
                        ],
                    },
                }
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-1",
                    "employee_name": "测试员工",
                    "department_name": "仓库部",
                    "employee_no": "A001",
                    "attendance_user_id": "emp-1",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "DEV_A",
                    "effective_from": "2026-01-01",
                }
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers(),
        json={
            "rule_id": "rule-preview",
            "rule_code": "PREVIEW",
            "rule_name": "周日单休",
            "definition": {
                "mode": "WEEKLY_PATTERN",
                "rest_weekdays": ["SUNDAY"],
            },
            "effective_from": "2026-01-01",
            "status": "ACTIVE",
        },
    ).status_code == 201
    assert client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=headers(),
        json={
            "binding_id": "binding-preview",
            "attendance_group_id": "office",
            "personnel_group_code": "DEV_A",
            "shift_id": "A",
            "rule_id": "rule-preview",
            "effective_from": "2026-01-01",
        },
    ).status_code == 201
    generated = client.post(
        "/api/hr-attendance/schedules/generate",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert generated.status_code == 201


def test_settings_reject_missing_service_token(monkeypatch):
    monkeypatch.delenv("HR_ATTENDANCE_SERVICE_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="HR_ATTENDANCE_SERVICE_TOKEN"):
        Settings.from_env()


def test_feishu_schedule_write_switch_is_independent(monkeypatch):
    monkeypatch.setenv("HR_ATTENDANCE_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("FEISHU_WRITE_ENABLED", "false")
    monkeypatch.setenv("FEISHU_SCHEDULE_WRITE_ENABLED", "true")
    settings = Settings.from_env()
    assert settings.feishu_write_enabled is False
    assert settings.feishu_schedule_write_enabled is True


def test_service_rejects_missing_or_invalid_service_token():
    client = build_client()
    response = client.get(
        "/api/hr-attendance/companies",
        headers={
            "X-Portal-Uid": "1001",
            "X-Portal-Tenant-Id": "1",
            "X-Portal-Permissions": "attendance:company:read",
            "X-Allowed-Company-Ids": "C1",
        },
    )
    assert response.status_code == 401

    response = client.get(
        "/api/hr-attendance/companies",
        headers={**headers(), "Authorization": "Bearer wrong"},
    )
    assert response.status_code == 401


def test_company_list_is_filtered_by_trusted_scope():
    client = build_client()
    seed_company(client, "C1")
    seed_company(client, "C2")

    response = client.get(
        "/api/hr-attendance/companies",
        headers=headers("C1"),
    )
    assert response.status_code == 200
    assert [item["company_id"] for item in response.json()] == ["C1"]

    response = client.get(
        "/api/hr-attendance/companies/C2/employees",
        headers=headers("C1"),
    )
    assert response.status_code == 403


def test_employee_assignment_update_only_changes_assignment_fields():
    client = build_client()
    seed_company(client)
    assert client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={
            "items": [
                {"attendance_group_id": "office", "group_name": "办公室考勤"},
                {"attendance_group_id": "warehouse", "group_name": "仓库考勤"},
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={
            "items": [
                {"shift_id": "A", "shift_name": "A班"},
                {"shift_id": "W", "shift_name": "仓库班"},
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-assignment",
                    "employee_name": "测试员工",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "DEV_A",
                    "effective_from": "2026-01-01",
                }
            ]
        },
    ).status_code == 200

    response = client.patch(
        "/api/hr-attendance/companies/C1/employees/emp-assignment",
        headers=headers(),
        json={
            "attendance_group_id": "warehouse",
            "shift_id": "W",
            "personnel_group_code": "WAREHOUSE",
        },
    )
    assert response.status_code == 200
    assert response.json()["attendance_group_id"] == "warehouse"
    assert response.json()["shift_id"] == "W"
    assert response.json()["personnel_group_code"] == "WAREHOUSE"

    response = client.patch(
        "/api/hr-attendance/companies/C2/employees/emp-assignment",
        headers=headers("C1,C2"),
        json={"personnel_group_code": "CROSS_COMPANY"},
    )
    assert response.status_code == 404


def test_rolling_scheduler_fills_current_and_next_twelve_months():
    client = build_client()
    seed_company(client)
    assert client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={
            "items": [
                {"attendance_group_id": "office", "group_name": "办公室考勤"}
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={"items": [{"shift_id": "A", "shift_name": "A班"}]},
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-scheduler",
                    "employee_name": "调度测试",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "DEV_A",
                    "effective_from": "2020-01-01",
                }
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers(),
        json={
            "rule_id": "rule-scheduler",
            "rule_code": "SCHEDULER",
            "rule_name": "周日单休",
            "definition": {
                "mode": "WEEKLY_PATTERN",
                "rest_weekdays": ["SUNDAY"],
            },
            "effective_from": "2020-01-01",
            "status": "ACTIVE",
        },
    ).status_code == 201
    assert client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=headers(),
        json={
            "binding_id": "binding-scheduler",
            "attendance_group_id": "office",
            "personnel_group_code": "DEV_A",
            "shift_id": "A",
            "rule_id": "rule-scheduler",
            "effective_from": "2020-01-01",
        },
    ).status_code == 201

    result = run_rolling_schedule(client.app.state.database)
    assert result == {"generated": 13, "skipped": 0, "failed": 0}

    response = client.get(
        "/api/hr-attendance/schedules/runs",
        headers=headers(),
        params={"company_id": "C1", "limit": 30},
    )
    assert response.status_code == 200
    assert len({item["month"] for item in response.json()}) == 13


def test_monthly_schedule_generation_uses_group_personnel_group_and_shift():
    client = build_client()
    seed_company(client)

    response = client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_group_id": "office",
                    "group_name": "办公室考勤",
                }
            ]
        },
    )
    assert response.status_code == 200

    response = client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={
            "items": [
                {
                    "shift_id": "A",
                    "shift_name": "A班",
                    "rules": {"on_time": "08:45", "off_time": "18:00"},
                },
                {"shift_id": "REST", "shift_name": "休息"},
            ]
        },
    )
    assert response.status_code == 200

    response = client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-1",
                    "employee_name": "测试员工",
                    "department_id": "dev",
                    "department_name": "开发部",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "DEV_A",
                    "effective_from": "2026-12-01",
                }
            ]
        },
    )
    assert response.status_code == 200

    response = client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers(),
        json={
            "rule_id": "rule-single-rest",
            "rule_code": "SINGLE_REST",
            "rule_name": "每周单休",
            "definition": {
                "mode": "WEEKLY_PATTERN",
                "rest_weekdays": ["SUNDAY"],
            },
            "effective_from": "2026-12-01",
            "status": "ACTIVE",
        },
    )
    assert response.status_code == 201

    response = client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=headers(),
        json={
            "binding_id": "bind-off-dev-a-a",
            "attendance_group_id": "office",
            "personnel_group_code": "DEV_A",
            "shift_id": "A",
            "rule_id": "rule-single-rest",
            "effective_from": "2026-12-01",
        },
    )
    assert response.status_code == 201

    response = client.post(
        "/api/hr-attendance/schedules/generate",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert response.status_code == 201
    run = response.json()
    assert run["status"] == "COMPLETED"
    assert run["employee_count"] == 1
    assert run["schedule_count"] == 31
    assert run["anomaly_count"] == 0

    response = client.get(
        "/api/hr-attendance/schedules",
        headers=headers(),
        params={"company_id": "C1", "month": "2026-12"},
    )
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 31
    rest_days = [item for item in rows if item["day_state"] == "REST"]
    assert [item["work_date"] for item in rest_days] == [
        "2026-12-06",
        "2026-12-13",
        "2026-12-20",
        "2026-12-27",
    ]
    assert all(item["attendance_group_id"] == "office" for item in rows)
    assert all(item["personnel_group_code"] == "DEV_A" for item in rows)
    assert all(item["rule_id"] == "rule-single-rest" for item in rows)

    response = client.post(
        "/api/hr-attendance/schedules/export",
        headers=headers(),
        json={
            "company_id": "C1",
            "start_month": "2026-12",
            "end_month": "2026-12",
            "format": "xlsx",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )
    workbook = load_workbook(BytesIO(response.content), read_only=True)
    assert workbook.sheetnames == ["2026-12"]
    sheet = workbook["2026-12"]
    assert sheet.max_row == 32


def test_feishu_general_export_matches_configured_template_layout():
    client = build_client()
    seed_single_employee_schedule(client)

    response = client.post(
        "/api/hr-attendance/schedules/export",
        headers=headers(),
        json={
            "company_id": "C1",
            "months": ["2026-11", "2026-12"],
            "employee_ids": ["emp-1"],
            "format": "xlsx",
            "export_type": "FEISHU_GENERAL",
            "include_rest": False,
        },
    )
    assert response.status_code == 200
    assert "feishu-general" in response.headers["content-disposition"]
    workbook = load_workbook(BytesIO(response.content))
    assert workbook.sheetnames == ["2026-11", "2026-12", "sheet2"]
    assert workbook["2026-11"].max_row == 4

    sheet = workbook["2026-12"]
    assert sheet["A1"].value == "Company C1考勤排班表"
    assert sheet["A4"].value == "UID"
    assert sheet["B4"].value == "部门"
    assert sheet["C4"].value == "工号"
    assert sheet["D4"].value == "姓名"
    assert sheet["E4"].value == "2026/12/1\n周二"
    assert sheet["AI4"].value == "2026/12/31\n周四"
    assert sheet["A5"].value == "emp-1"
    assert sheet["B5"].value == "仓库部"
    assert sheet["C5"].value == "A001"
    assert sheet["D5"].value == "测试员工"
    assert sheet["E5"].value == "A班"
    assert sheet["J5"].value == "休息"
    assert "A1:AI1" in {str(item) for item in sheet.merged_cells.ranges}
    assert "A2:AI2" in {str(item) for item in sheet.merged_cells.ranges}
    assert "A3:AI3" in {str(item) for item in sheet.merged_cells.ranges}
    assert (
        sheet.data_validations.dataValidation[0].formula1
        == "sheet2!$A$2:$A$3"
    )

    legend = workbook["sheet2"]
    assert legend["A2"].value == "A班"
    assert legend["C2"].value == "班次时段: 08:45 ~ 18:00\n休息时段: 12:00 ~ 13:30"
    assert legend["A3"].value == "休息"


def test_feishu_general_export_rejects_csv():
    client = build_client()
    seed_single_employee_schedule(client)
    response = client.post(
        "/api/hr-attendance/schedules/export",
        headers=headers(),
        json={
            "company_id": "C1",
            "months": ["2026-12"],
            "format": "csv",
            "export_type": "FEISHU_GENERAL",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "飞书通用格式仅支持 XLSX"


def test_audit_records_request_operator_ip_and_business_action():
    client = build_client()
    seed_company(client)

    response = client.get(
        "/api/hr-attendance/audit-events",
        headers=headers(),
        params={"company_id": "C1", "limit": 100},
    )
    assert response.status_code == 200
    events = response.json()
    business = next(item for item in events if item["action"] == "company.create")
    request = next(item for item in events if item["action"] == "api.create")
    assert business["event_kind"] == "BUSINESS"
    assert business["operator_name"] == "Test HR"
    assert request["event_kind"] == "REQUEST"
    assert request["portal_uid"] == "1001"
    assert request["ip_address"] == "203.0.113.10"
    assert request["http_method"] == "POST"
    assert request["request_path"] == "/api/hr-attendance/companies"


def test_schedule_submission_preview_custom_export_and_history(monkeypatch):
    monkeypatch.setattr(
        attendance_api,
        "_feishu_group_members",
        lambda session, company_id, group_ids: {"office": {"emp-1"}},
    )
    client = build_client()
    seed_single_employee_schedule(client)
    with client.app.state.database.session_factory() as session:
        session.add(
            ScheduleApprover(
                company_id="C1",
                user_id="approver-1",
                user_name="固定审核人",
                group_ids=["office"],
                group_names=["办公室考勤"],
                source_connector_id="connector-1",
                status="ACTIVE",
                is_selected=True,
            )
        )
        session.commit()

    preview = client.post(
        "/api/hr-attendance/schedules/submission-preview",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert preview.status_code == 201
    body = preview.json()
    assert body["status"] == "PREVIEW_PASSED"
    assert body["mode"] == "DRY_RUN"
    assert body["employee_count"] == 1
    assert body["schedule_count"] == 31
    assert body["operator_user_id"] == "approver-1"
    assert body["operator_name"] == "固定审核人"
    assert body["errors"] == []
    assert next(
        item for item in body["checks"] if item["code"] == "GROUP_MEMBERSHIP"
    )["status"] == "PASS"
    assert body["preview"] == {
        "add_count": 27,
        "update_count": 0,
        "skip_count": 4,
        "blocked_count": 0,
        "writer_enabled": False,
        "operator_user_id": "approver-1",
        "operator_name": "固定审核人",
    }

    history = client.get(
        "/api/hr-attendance/schedules/submissions",
        headers=headers(),
        params={"company_id": "C1", "month": "2026-12"},
    )
    assert history.status_code == 200
    assert [item["submission_id"] for item in history.json()] == [
        body["submission_id"]
    ]
    created_date = body["created_at"][:10]
    ranged_history = client.get(
        "/api/hr-attendance/schedules/submissions",
        headers=headers(),
        params={
            "company_id": "C1",
            "date_from": created_date,
            "date_to": created_date,
        },
    )
    assert ranged_history.status_code == 200
    assert [item["submission_id"] for item in ranged_history.json()] == [
        body["submission_id"]
    ]

    exported = client.post(
        "/api/hr-attendance/schedules/export",
        headers=headers(),
        json={
            "company_id": "C1",
            "months": ["2026-11", "2026-12"],
            "employee_ids": ["emp-1"],
            "format": "xlsx",
            "include_rest": False,
        },
    )
    assert exported.status_code == 200
    workbook = load_workbook(BytesIO(exported.content), read_only=True)
    assert workbook.sheetnames == ["2026-11", "2026-12"]
    assert workbook["2026-11"].max_row == 1
    assert workbook["2026-12"].max_row == 28


def test_schedule_submission_blocks_employee_outside_attendance_group(
    monkeypatch,
):
    monkeypatch.setattr(
        attendance_api,
        "_feishu_group_members",
        lambda session, company_id, group_ids: {"office": {"someone-else"}},
    )
    client = build_client()
    seed_single_employee_schedule(client)
    with client.app.state.database.session_factory() as session:
        session.add(
            ScheduleApprover(
                company_id="C1",
                user_id="approver-1",
                user_name="固定审核人",
                group_ids=["office"],
                group_names=["办公室考勤"],
                source_connector_id="connector-1",
                status="ACTIVE",
                is_selected=True,
            )
        )
        session.commit()

    preview = client.post(
        "/api/hr-attendance/schedules/submission-preview",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert preview.status_code == 201
    body = preview.json()
    assert body["status"] == "BLOCKED"
    assert body["errors"][0]["code"] == "EMPLOYEE_NOT_IN_ATTENDANCE_GROUP"
    assert body["errors"][0]["employee_name"] == "测试员工"


def test_schedule_write_error_is_converted_to_readable_reason():
    employee = SimpleNamespace(
        attendance_employee_id="emp-1",
        employee_name="测试员工",
        attendance_group_id="office",
    )
    errors, result = explain_schedule_write_error(
        FeishuScheduleNotEffectiveError(
            "attendance schedule partially not effective",
            code=0,
            raw_message='{"user-1":[20270104]}',
        ),
        employees_by_user_id={"user-1": employee},
        group_names={"office": "办公室考勤"},
    )
    assert result["ok"] is False
    assert errors == [
        {
            "code": "FEISHU_SCHEDULE_NOT_EFFECTIVE",
            "message": "飞书返回部分人员或日期未生效",
            "reason": (
                "人员未加入目标考勤组、考勤组与人员不匹配，"
                "或目标日期不接受排班；请先核验飞书考勤组成员。"
            ),
            "employee_id": "emp-1",
            "user_id": "user-1",
            "employee_name": "测试员工",
            "group_id": "office",
            "group_name": "办公室考勤",
            "dates": ["2027-01-04"],
            "raw_message": '{"user-1":[20270104]}',
        }
    ]


def test_schedule_submission_write_error_is_persisted(monkeypatch):
    monkeypatch.setattr(
        attendance_api,
        "_feishu_group_members",
        lambda session, company_id, group_ids: {"office": {"emp-1"}},
    )

    class FakeAttendance:
        def add_schedule(self, **_: object) -> list[dict]:
            raise FeishuScheduleNotEffectiveError(
                "attendance schedule partially not effective",
                code=0,
                raw_message='{"emp-1":[20261201]}',
            )

    class FakeSyncService:
        def __init__(self, session: object, connector: object):
            self.attendance = FakeAttendance()

    monkeypatch.setattr(attendance_api, "FeishuSyncService", FakeSyncService)
    client = build_client(schedule_write_enabled=True)
    seed_single_employee_schedule(client)
    with client.app.state.database.session_factory() as session:
        session.add(
            FeishuConnector(
                connector_id="connector-1",
                company_id="C1",
                connector_name="测试机器人",
                app_id="cli_test",
                secret_env="TEST_FEISHU_SECRET",
                capabilities=["attendance"],
                status="ACTIVE",
                is_default=True,
            )
        )
        session.add(
            ScheduleApprover(
                company_id="C1",
                user_id="approver-1",
                user_name="固定审核人",
                group_ids=["office"],
                group_names=["办公室考勤"],
                source_connector_id="connector-1",
                status="ACTIVE",
                is_selected=True,
            )
        )
        session.commit()

    preview = client.post(
        "/api/hr-attendance/schedules/submission-preview",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert preview.status_code == 201
    preview_body = preview.json()
    assert preview_body["status"] == "PREVIEW_PASSED"

    submitted = client.post(
        (
            "/api/hr-attendance/schedules/submission/"
            f"{preview_body['submission_id']}/submit"
        ),
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert submitted.status_code == 200
    body = submitted.json()
    assert body["status"] == "FAILED"
    assert body["errors"][0]["code"] == "FEISHU_SCHEDULE_NOT_EFFECTIVE"
    assert body["errors"][0]["employee_name"] == "测试员工"
    assert body["errors"][0]["dates"] == ["2026-12-01"]
    assert body["write_result"]["successful_rows"] == 0


def test_missing_binding_creates_anomaly_without_schedules():
    client = build_client()
    seed_company(client)
    client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={"items": [{"shift_id": "A", "shift_name": "A班"}]},
    )
    client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-1",
                    "employee_name": "测试员工",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "DEV_A",
                }
            ]
        },
    )

    response = client.post(
        "/api/hr-attendance/schedules/generate",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "COMPLETED_WITH_ANOMALIES"
    assert body["schedule_count"] == 0
    assert body["anomaly_count"] == 1
    anomaly = body["anomalies"][0]
    assert anomaly["code"] == "BINDING_NOT_FOUND"
    assert anomaly["employee_name"] == "测试员工"
    assert anomaly["attendance_group_name"] == "office"
    assert anomaly["shift_name"] == "A班"
    assert anomaly["personnel_group_code"] == "DEV_A"
    assert anomaly["technical_detail"] == "office/DEV_A/A"
    assert anomaly["date"] == "2026-12-01"
    assert anomaly["end_date"] == "2026-12-31"
    assert anomaly["date_count"] == 31
    assert "未找到匹配的规则绑定" in anomaly["message"]
    assert "规则绑定" in anomaly["message"]


def test_generation_warns_for_rest_shift_9_and_unassigned_but_skips_schedules():
    client = build_client()
    seed_company(client)
    client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-9",
                    "employee_name": "休息码员工",
                    "attendance_group_id": "office",
                    "shift_id": "9",
                    "personnel_group_code": "UNASSIGNED",
                },
                {
                    "attendance_employee_id": "emp-unassigned",
                    "employee_name": "未分配员工",
                    "attendance_group_id": "office",
                    "shift_id": "UNASSIGNED",
                    "personnel_group_code": "UNASSIGNED",
                },
            ]
        },
    )
    response = client.post(
        "/api/hr-attendance/schedules/generate",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["schedule_count"] == 0
    assert body["anomaly_count"] == 2
    assert {item["shift_id"] for item in body["anomalies"]} == {"9", "UNASSIGNED"}
    assert all(item["date_count"] == 31 for item in body["anomalies"])


def test_connector_sync_endpoint_returns_sync_summary(monkeypatch):
    class FakeSyncService:
        def __init__(self, session, connector):
            self.session = session
            self.connector = connector

        def sync(self):
            return SyncResult(groups=1, employees=3, shifts=4)

    monkeypatch.setattr(
        attendance_api,
        "FeishuSyncService",
        FakeSyncService,
    )
    client = build_client()
    seed_company(client)
    response = client.post(
        "/api/hr-attendance/companies/C1/connectors",
        headers=headers(),
        json={
            "connector_id": "connector-1",
            "connector_name": "测试机器人",
            "app_id": "cli_test",
            "secret_env": "TEST_FEISHU_SECRET",
        },
    )
    assert response.status_code == 201

    response = client.post(
        "/api/hr-attendance/companies/C1/connectors/connector-1/sync",
        headers=headers(),
    )
    assert response.status_code == 200
    assert response.json() == {
        "connector_id": "connector-1",
        "groups": 1,
        "employees": 3,
        "shifts": 4,
        "deactivated_employees": 0,
        "out_of_attendance_employees": 0,
        "tenant_key": None,
        "inferred_shift_employees": 0,
        "inferred_personnel_groups": 0,
        "warnings": [],
    }
    status_response = client.get(
        "/api/hr-attendance/companies/C1/connector-sync/status",
        headers=headers(),
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "SUCCESS"
    assert status_response.json()["running"] is False


def test_connector_sync_status_blocks_duplicate_and_survives_reopen(monkeypatch):
    started = threading.Event()
    release = threading.Event()

    class BlockingSyncService:
        def __init__(self, session, connector):
            pass

        def sync(self):
            started.set()
            assert release.wait(5)
            return SyncResult(groups=2, employees=10, shifts=3)

    monkeypatch.setattr(
        attendance_api,
        "FeishuSyncService",
        BlockingSyncService,
    )
    client = build_client()
    seed_company(client)
    assert client.post(
        "/api/hr-attendance/companies/C1/connectors",
        headers=headers(),
        json={
            "connector_id": "connector-lock",
            "connector_name": "并发测试机器人",
            "app_id": "cli_lock",
            "secret_env": "TEST_FEISHU_SECRET",
        },
    ).status_code == 201

    first_response: list[int] = []
    worker = threading.Thread(
        target=lambda: first_response.append(
            client.post(
                "/api/hr-attendance/companies/C1/connectors/connector-lock/sync",
                headers=headers(),
            ).status_code
        )
    )
    worker.start()
    assert started.wait(5)

    status = client.get(
        "/api/hr-attendance/companies/C1/connector-sync/status",
        headers=headers(),
    )
    assert status.status_code == 200
    assert status.json()["status"] == "RUNNING"
    assert status.json()["running"] is True

    duplicate = client.post(
        "/api/hr-attendance/companies/C1/connectors/connector-lock/sync",
        headers=headers(),
    )
    assert duplicate.status_code == 409
    release.set()
    worker.join(timeout=5)
    assert first_response == [200]
    finished = client.get(
        "/api/hr-attendance/companies/C1/connector-sync/status",
        headers=headers(),
    )
    assert finished.json()["status"] == "SUCCESS"


def test_rule_and_binding_crud_filters_group_shifts_and_assigns_employee():
    client = build_client()
    seed_company(client)
    assert client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={
            "items": [
                {"attendance_group_id": "office", "group_name": "办公室考勤"}
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={
            "items": [
                {"shift_id": "A", "shift_name": "A班"},
                {"shift_id": "B", "shift_name": "B班"},
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-auto",
                    "employee_name": "自动配对员工",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "AUTO_OFFICE_A",
                }
            ]
        },
    ).status_code == 200
    with client.app.state.database.session_factory() as session:
        session.add(
            AttendanceGroupShiftSnapshot(
                company_id="C1",
                attendance_group_id="office",
                shift_id="A",
            )
        )
        session.commit()

    rule_payload = {
        "rule_id": "rule-crud",
        "rule_code": "RULE_CRUD",
        "rule_name": "规则 CRUD",
        "definition": {
            "mode": "WEEKLY_PATTERN",
            "rest_weekdays": ["SUNDAY"],
        },
        "note": "测试规则备注",
        "effective_from": "2026-01-01",
        "status": "ACTIVE",
    }
    created_rule = client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers(),
        json=rule_payload,
    )
    assert created_rule.status_code == 201
    updated_rule = client.patch(
        "/api/hr-attendance/companies/C1/rules/rule-crud",
        headers=headers(),
        json={"rule_name": "规则 CRUD 已修改"},
    )
    assert updated_rule.status_code == 200
    assert updated_rule.json()["version"] == 2
    assert updated_rule.json()["note"] == "测试规则备注"
    assert updated_rule.json()["created_by"] == "Test HR"
    rule_detail = client.get(
        "/api/hr-attendance/companies/C1/rules/rule-crud",
        headers=headers(),
    )
    assert rule_detail.status_code == 200
    assert [item["action"] for item in rule_detail.json()["change_log"]] == [
        "rule.update",
        "rule.create",
    ]

    group_shifts = client.get(
        "/api/hr-attendance/companies/C1/attendance-group-shifts",
        headers=headers(),
    )
    assert group_shifts.status_code == 200
    assert group_shifts.json()[0]["shifts"] == [
        {
            "shift_id": "A",
            "shift_name": "A班",
            "personnel_group_codes": ["AUTO_OFFICE_A"],
        }
    ]

    created_binding = client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=headers(),
        json={
            "binding_id": "binding-crud",
            "attendance_group_id": "office",
            "personnel_group_code": "OFFICE_A",
            "shift_id": "A",
            "rule_id": "rule-crud",
            "effective_from": "2026-01-01",
            "priority": 100,
            "note": "测试绑定备注",
        },
    )
    assert created_binding.status_code == 201
    assert created_binding.json()["assigned_employee_count"] == 1
    assert created_binding.json()["note"] == "测试绑定备注"
    assert created_binding.json()["created_by"] == "Test HR"
    employees = client.get(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        params={"in_attendance_only": "true"},
    )
    assert employees.json()[0]["personnel_group_code"] == "OFFICE_A"

    group_shifts_after_binding = client.get(
        "/api/hr-attendance/companies/C1/attendance-group-shifts",
        headers=headers(),
    )
    assert group_shifts_after_binding.status_code == 200
    assert group_shifts_after_binding.json()[0]["shifts"][0][
        "personnel_group_codes"
    ] == ["OFFICE_A"]

    updated_binding = client.patch(
        "/api/hr-attendance/companies/C1/rule-bindings/binding-crud",
        headers=headers(),
        json={"priority": 120},
    )
    assert updated_binding.status_code == 200
    assert updated_binding.json()["priority"] == 120
    binding_detail = client.get(
        "/api/hr-attendance/companies/C1/rule-bindings/binding-crud",
        headers=headers(),
    )
    assert binding_detail.status_code == 200
    assert binding_detail.json()["updated_by"] == "Test HR"
    assert binding_detail.json()["change_log"][0]["action"] == "binding.update"

    blocked_rule_delete = client.delete(
        "/api/hr-attendance/companies/C1/rules/rule-crud",
        headers=headers(),
    )
    assert blocked_rule_delete.status_code == 409
    assert client.delete(
        "/api/hr-attendance/companies/C1/rule-bindings/binding-crud",
        headers=headers(),
    ).status_code == 200
    assert client.delete(
        "/api/hr-attendance/companies/C1/rules/rule-crud",
        headers=headers(),
    ).status_code == 200


def test_rule_name_is_unique_within_company_but_reusable_across_companies():
    client = build_client()
    seed_company(client, "C1")
    seed_company(client, "C2")
    payload = {
        "rule_id": "rule-name-1",
        "rule_code": "RULE_NAME_1",
        "rule_name": "同名排班规则",
        "definition": {
            "mode": "WEEKLY_PATTERN",
            "rest_weekdays": ["SUNDAY"],
        },
        "effective_from": "2026-01-01",
        "status": "ACTIVE",
    }
    assert client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers("C1"),
        json=payload,
    ).status_code == 201
    duplicate = client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers("C1"),
        json={
            **payload,
            "rule_id": "rule-name-2",
            "rule_code": "RULE_NAME_2",
        },
    )
    assert duplicate.status_code == 409
    assert "规则名称已存在" in duplicate.json()["detail"]

    created_other = client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers("C1"),
        json={
            **payload,
            "rule_id": "rule-name-3",
            "rule_code": "RULE_NAME_3",
            "rule_name": "另一个规则",
        },
    )
    assert created_other.status_code == 201
    updated_duplicate = client.patch(
        "/api/hr-attendance/companies/C1/rules/rule-name-3",
        headers=headers("C1"),
        json={"rule_name": "同名排班规则"},
    )
    assert updated_duplicate.status_code == 409

    same_name_other_company = client.post(
        "/api/hr-attendance/companies/C2/rules",
        headers=headers("C2"),
        json={**payload, "rule_id": "rule-name-c2"},
    )
    assert same_name_other_company.status_code == 201


def test_connector_crud_and_default_robot_selection(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_SECRET_ONE", "secret-one")
    monkeypatch.setenv(
        "ATTENDANCE_CONNECTOR_SECRET_STORE",
        str(tmp_path / "connector-secrets.json"),
    )
    client = build_client()
    seed_company(client)
    first = client.post(
        "/api/hr-attendance/companies/C1/connectors",
        headers=headers(),
        json={
            "connector_id": "connector-one",
            "connector_name": "机器人一",
            "app_id": "cli_one",
            "secret_env": "TEST_SECRET_ONE",
        },
    )
    assert first.status_code == 201
    assert first.json()["is_default"] is True
    assert first.json()["secret_available"] is True

    second = client.post(
        "/api/hr-attendance/companies/C1/connectors",
        headers=headers(),
        json={
            "connector_id": "connector-two",
            "connector_name": "机器人二",
            "app_id": "cli_two",
            "secret_env": "TEST_SECRET_TWO",
        },
    )
    assert second.status_code == 201
    assert second.json()["is_default"] is False

    selected = client.patch(
        "/api/hr-attendance/companies/C1/connectors/connector-two",
        headers=headers(),
        json={"is_default": True, "connector_name": "机器人二（当前）"},
    )
    assert selected.status_code == 200
    assert selected.json()["is_default"] is True
    listed = client.get(
        "/api/hr-attendance/companies/C1/connectors",
        headers=headers(),
    )
    assert listed.status_code == 200
    assert listed.json()[0]["connector_id"] == "connector-two"
    assert sum(item["is_default"] for item in listed.json()) == 1

    blocked_delete = client.delete(
        "/api/hr-attendance/companies/C1/connectors/connector-two",
        headers=headers(),
    )
    assert blocked_delete.status_code == 409

    credential_updated = client.patch(
        "/api/hr-attendance/companies/C1/connectors/connector-two",
        headers=headers(),
        json={
            "connector_name": "机器人二",
            "app_id": "cli_two_new",
            "secret": "secret-two-new",
        },
    )
    assert credential_updated.status_code == 200
    assert credential_updated.json()["secret_available"] is True
    assert "secret-two-new" not in credential_updated.text
    assert "secret" not in credential_updated.json()
    assert os.getenv("TEST_SECRET_TWO") == "secret-two-new"

    switched = client.patch(
        "/api/hr-attendance/companies/C1/connectors/connector-one",
        headers=headers(),
        json={"is_default": True},
    )
    assert switched.status_code == 200
    deleted = client.delete(
        "/api/hr-attendance/companies/C1/connectors/connector-two",
        headers=headers(),
    )
    assert deleted.status_code == 200
    assert deleted.json()["connector_id"] == "connector-two"


def test_schedule_approver_sync_and_selection(monkeypatch):
    client = build_client()
    seed_company(client)
    client.post(
        "/api/hr-attendance/companies/C1/connectors",
        headers=headers(),
        json={
            "connector_id": "connector-approver",
            "connector_name": "审核机器人",
            "app_id": "cli_approver",
            "secret_env": "TEST_APPROVER_SECRET",
        },
    )

    class FakeApproverSyncService:
        def __init__(self, session, connector):
            self.session = session
            self.connector = connector

        def sync(self):
            self.session.add_all(
                [
                    ScheduleApprover(
                        company_id="C1",
                        user_id="leader-a",
                        user_name="负责人 A",
                        group_ids=["office"],
                        group_names=["办公室考勤"],
                        source_connector_id=self.connector.connector_id,
                        status="ACTIVE",
                        is_selected=False,
                    ),
                    ScheduleApprover(
                        company_id="C1",
                        user_id="leader-b",
                        user_name="负责人 B",
                        group_ids=["office"],
                        group_names=["办公室考勤"],
                        source_connector_id=self.connector.connector_id,
                        status="ACTIVE",
                        is_selected=False,
                    ),
                ]
            )
            self.session.flush()
            return {
                "connector_id": self.connector.connector_id,
                "connector_name": self.connector.connector_name,
                "group_count": 1,
                "approver_count": 2,
                "synced_at": "2026-12-07T00:00:00+00:00",
                "approvers": [],
            }

    monkeypatch.setattr(
        attendance_api,
        "ScheduleApproverSyncService",
        FakeApproverSyncService,
    )
    synced = client.post(
        "/api/hr-attendance/companies/C1/schedule-approvers/sync",
        headers=headers(),
    )
    assert synced.status_code == 200
    assert synced.json()["approver_count"] == 2

    selected = client.post(
        "/api/hr-attendance/companies/C1/schedule-approvers/leader-a/select",
        headers=headers(),
    )
    assert selected.status_code == 200
    assert selected.json()["is_selected"] is True
    listed = client.get(
        "/api/hr-attendance/companies/C1/schedule-approvers",
        headers=headers(),
    )
    assert listed.status_code == 200
    assert listed.json()[0]["user_id"] == "leader-a"
    assert sum(item["is_selected"] for item in listed.json()) == 1


def test_only_attendance_members_enter_schedules_and_remove_assignment():
    client = build_client()
    seed_company(client)
    assert client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={
            "items": [
                {"attendance_group_id": "office", "group_name": "办公室考勤"}
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={
            "items": [
                {"shift_id": "A", "shift_name": "A班"},
                {"shift_id": "UNASSIGNED", "shift_name": "未分配"},
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "member-1",
                    "employee_name": "考勤员工",
                    "attendance_user_id": "user-1",
                    "attendance_group_id": "office",
                    "in_attendance": True,
                    "shift_id": "A",
                    "personnel_group_code": "DEV_A",
                    "effective_from": "2026-01-01",
                },
                {
                    "attendance_employee_id": "member-2",
                    "employee_name": "普通员工",
                    "attendance_group_id": None,
                    "in_attendance": False,
                    "shift_id": "UNASSIGNED",
                    "personnel_group_code": "UNASSIGNED",
                    "effective_from": "2026-01-01",
                },
            ]
        },
    ).status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=headers(),
        json={
            "rule_id": "rule-membership",
            "rule_code": "MEMBERSHIP",
            "rule_name": "考勤成员测试",
            "definition": {
                "mode": "WEEKLY_PATTERN",
                "rest_weekdays": ["SUNDAY"],
            },
            "effective_from": "2026-01-01",
            "status": "ACTIVE",
        },
    ).status_code == 201
    assert client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=headers(),
        json={
            "binding_id": "binding-membership",
            "attendance_group_id": "office",
            "personnel_group_code": "DEV_A",
            "shift_id": "A",
            "rule_id": "rule-membership",
            "effective_from": "2026-01-01",
        },
    ).status_code == 201

    generated = client.post(
        "/api/hr-attendance/schedules/generate",
        headers=headers(),
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert generated.status_code == 201
    assert generated.json()["employee_count"] == 1
    assert generated.json()["schedule_count"] == 31

    schedules = client.get(
        "/api/hr-attendance/schedules",
        headers=headers(),
        params={"company_id": "C1", "month": "2026-12"},
    )
    assert schedules.status_code == 200
    assert {item["attendance_employee_id"] for item in schedules.json()} == {
        "member-1"
    }

    employees = client.get(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        params={"in_attendance_only": "true"},
    )
    assert employees.status_code == 200
    assert [item["attendance_employee_id"] for item in employees.json()] == [
        "member-1"
    ]

    overview = client.get(
        "/api/hr-attendance/overview",
        headers=headers(),
        params={"company_id": "C1"},
    )
    assert overview.status_code == 200
    assert overview.json()["employee_count"] == 1
    assert overview.json()["roster_count"] == 2
    assert overview.json()["non_attendance_count"] == 1

    removed = client.delete(
        "/api/hr-attendance/companies/C1/employees/member-1/assignment",
        headers=headers(),
    )
    assert removed.status_code == 200
    assert removed.json()["in_attendance"] is False
    assert removed.json()["attendance_group_id"] is None


def test_calendar_scope_filters_shift_and_can_sync_to_another_company():
    client = build_client()
    seed_company(client, "C1")
    seed_company(client, "C2")
    all_headers = headers("C1,C2")

    for company_id, group_id, shift_id in (
        ("C1", "office", "shift-a"),
        ("C2", "target-office", "target-shift-a"),
    ):
        assert client.post(
            f"/api/hr-attendance/companies/{company_id}/attendance-groups",
            headers=all_headers,
            json={
                "items": [
                    {
                        "attendance_group_id": group_id,
                        "group_name": "办公室考勤",
                    }
                ]
            },
        ).status_code == 200
        assert client.post(
            f"/api/hr-attendance/companies/{company_id}/shifts",
            headers=all_headers,
            json={
                "items": [
                    {"shift_id": shift_id, "shift_name": "A班"}
                ]
            },
        ).status_code == 200

    assert client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=all_headers,
        json={"items": [{"shift_id": "shift-b", "shift_name": "B班"}]},
    ).status_code == 200
    employee = client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=all_headers,
        json={
            "items": [
                {
                    "attendance_employee_id": "scope-employee",
                    "employee_name": "范围员工",
                    "attendance_group_id": "office",
                    "in_attendance": True,
                    "shift_id": "shift-a",
                    "personnel_group_code": "OFFICE_A",
                    "effective_from": "2026-01-01",
                },
                {
                    "attendance_employee_id": "scope-employee-b",
                    "employee_name": "范围外员工",
                    "attendance_group_id": "office",
                    "in_attendance": True,
                    "shift_id": "shift-b",
                    "personnel_group_code": "OFFICE_B",
                    "effective_from": "2026-01-01",
                },
            ]
        },
    )
    assert employee.status_code == 200
    assert client.post(
        "/api/hr-attendance/companies/C1/rules",
        headers=all_headers,
        json={
            "rule_id": "scope-rule",
            "rule_code": "SCOPE_RULE",
            "rule_name": "范围测试规则",
            "definition": {
                "mode": "WEEKLY_PATTERN",
                "work_weekdays": [
                    "MONDAY",
                    "TUESDAY",
                    "WEDNESDAY",
                    "THURSDAY",
                    "FRIDAY",
                ],
            },
            "effective_from": "2026-01-01",
            "status": "ACTIVE",
        },
    ).status_code == 201
    assert client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=all_headers,
        json={
            "binding_id": "scope-binding-b",
            "attendance_group_id": "office",
            "personnel_group_code": "OFFICE_B",
            "shift_id": "shift-b",
            "rule_id": "scope-rule",
            "effective_from": "2026-01-01",
        },
    ).status_code == 201
    assert client.post(
        "/api/hr-attendance/companies/C1/rule-bindings",
        headers=all_headers,
        json={
            "binding_id": "scope-binding",
            "attendance_group_id": "office",
            "personnel_group_code": "OFFICE_A",
            "shift_id": "shift-a",
            "rule_id": "scope-rule",
            "effective_from": "2026-01-01",
        },
    ).status_code == 201

    created = client.post(
        "/api/hr-attendance/companies/C1/calendar",
        headers=all_headers,
        json={
            "items": [
                {
                    "work_date": "2026-12-02",
                    "day_type": "COMPANY_HOLIDAY",
                    "name": "指定班次休息",
                    "scope_type": "GROUP_SHIFT",
                    "scopes": [
                        {
                            "attendance_group_id": "office",
                            "shift_id": "shift-a",
                        }
                    ],
                }
            ]
        },
    )
    assert created.status_code == 200
    source_calendar = client.get(
        "/api/hr-attendance/companies/C1/calendar",
        headers=all_headers,
    ).json()
    assert source_calendar[0]["scope_type"] == "GROUP_SHIFT"
    generated = client.post(
        "/api/hr-attendance/schedules/generate",
        headers=all_headers,
        json={"company_id": "C1", "month": "2026-12"},
    )
    assert generated.status_code == 201
    schedules = client.get(
        "/api/hr-attendance/schedules",
        headers=all_headers,
        params={"company_id": "C1", "month": "2026-12"},
    ).json()
    december_second = {
        item["attendance_employee_id"]: item
        for item in schedules
        if item["work_date"] == "2026-12-02"
    }
    assert december_second["scope-employee"]["day_state"] == "REST"
    assert december_second["scope-employee-b"]["day_state"] == "WORK"

    preview = client.post(
        "/api/hr-attendance/companies/C1/calendar/sync-preview",
        headers=all_headers,
        json={
            "calendar_ids": [source_calendar[0]["id"]],
            "target_company_ids": ["C2"],
        },
    )
    assert preview.status_code == 200
    assert preview.json()["items"][0]["status"] == "READY"
    assert preview.json()["items"][0]["target_scopes"] == [
        {
            "attendance_group_id": "target-office",
            "shift_id": "target-shift-a",
        }
    ]

    synced = client.post(
        "/api/hr-attendance/companies/C1/calendar/sync",
        headers=all_headers,
        json={
            "calendar_ids": [source_calendar[0]["id"]],
            "target_company_ids": ["C2"],
        },
    )
    assert synced.status_code == 200
    assert synced.json()["summary"]["synced"] == 1
    target_calendar = client.get(
        "/api/hr-attendance/companies/C2/calendar",
        headers=all_headers,
    ).json()
    assert target_calendar[0]["name"] == "指定班次休息"
    assert target_calendar[0]["scopes"] == [
        {
            "attendance_group_id": "target-office",
            "shift_id": "target-shift-a",
        }
    ]
    target_id = target_calendar[0]["id"]
    updated = client.put(
        f"/api/hr-attendance/companies/C2/calendar/{target_id}",
        headers=all_headers,
        json={
            "work_date": "2026-12-02",
            "day_type": "COMPANY_HOLIDAY",
            "name": "同步后修改",
            "scope_type": "COMPANY",
            "scopes": [],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "同步后修改"
    assert updated.json()["scope_type"] == "COMPANY"

    deleted = client.delete(
        f"/api/hr-attendance/companies/C2/calendar/{target_id}",
        headers=all_headers,
    )
    assert deleted.status_code == 200
    assert client.get(
        "/api/hr-attendance/companies/C2/calendar",
        headers=all_headers,
    ).json() == []


def test_holiday_update_previews_overrides_and_audits():
    client = build_client()
    seed_company(client)
    expected = holiday_items("CN", 2026)
    created = client.post(
        "/api/hr-attendance/companies/C1/calendar",
        headers=headers(),
        json={
            "items": [
                {
                    "work_date": "2026-01-01",
                    "day_type": "COMPANY_HOLIDAY",
                    "name": "旧元旦安排",
                    "scope_type": "COMPANY",
                    "scopes": [],
                }
            ]
        },
    )
    assert created.status_code == 200

    preview = client.post(
        "/api/hr-attendance/companies/C1/calendar/holiday-update-preview",
        headers=headers(),
        json={"country": "CN", "year": 2026},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["summary"]["total"] == len(expected)
    assert body["summary"]["update"] == 1
    assert body["summary"]["create"] == len(expected) - 1
    assert body["summary"]["skip"] == 0
    assert next(
        item for item in body["items"] if item["work_date"] == "2026-01-01"
    )["action"] == "UPDATE"

    applied = client.post(
        "/api/hr-attendance/companies/C1/calendar/holiday-update",
        headers=headers(),
        json={"country": "CN", "year": 2026},
    )
    assert applied.status_code == 200
    applied_body = applied.json()
    assert applied_body["applied"] is True
    assert applied_body["changed_count"] == len(expected)

    repeated = client.post(
        "/api/hr-attendance/companies/C1/calendar/holiday-update-preview",
        headers=headers(),
        json={"country": "CN", "year": 2026},
    )
    assert repeated.status_code == 200
    assert repeated.json()["summary"] == {
        "create": 0,
        "update": 0,
        "skip": len(expected),
        "total": len(expected),
    }
    audit = client.get(
        "/api/hr-attendance/audit-events",
        headers=headers(),
        params={"company_id": "C1", "action": "calendar.holiday.update"},
    )
    assert audit.status_code == 200
    assert audit.json()[0]["detail"]["year"] == 2026
    assert audit.json()[0]["detail"]["summary"]["create"] == len(expected) - 1


def test_adjustment_reject_and_cancel_keep_audit_history():
    client = build_client()
    seed_single_employee_schedule(client)
    rejected_payload = {
        "override_id": "adjust-reject",
        "attendance_employee_id": "emp-1",
        "date_from": "2026-12-20",
        "date_to": "2026-12-20",
        "target_shift_id": "0",
        "reason": "测试驳回",
        "status": "DRAFT",
        "allow_holiday_work": False,
    }
    assert client.post(
        "/api/hr-attendance/companies/C1/adjustments",
        headers=headers(),
        json=rejected_payload,
    ).status_code == 201
    rejected = client.post(
        "/api/hr-attendance/companies/C1/adjustments/adjust-reject/reject",
        headers=headers(),
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert client.post(
        "/api/hr-attendance/companies/C1/adjustments/adjust-reject/approve",
        headers=headers(),
    ).status_code == 409

    approved_payload = {
        **rejected_payload,
        "override_id": "adjust-cancel",
        "date_from": "2026-12-21",
        "date_to": "2026-12-21",
        "reason": "测试撤销",
    }
    assert client.post(
        "/api/hr-attendance/companies/C1/adjustments",
        headers=headers(),
        json=approved_payload,
    ).status_code == 201
    assert client.post(
        "/api/hr-attendance/companies/C1/adjustments/adjust-cancel/approve",
        headers=headers(),
    ).status_code == 200
    cancelled = client.post(
        "/api/hr-attendance/companies/C1/adjustments/adjust-cancel/cancel",
        headers=headers(),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    rows = client.get(
        "/api/hr-attendance/companies/C1/adjustments",
        headers=headers(),
    ).json()
    statuses = {item["override_id"]: item["status"] for item in rows}
    assert statuses["adjust-reject"] == "REJECTED"
    assert statuses["adjust-cancel"] == "CANCELLED"
    audits = client.get(
        "/api/hr-attendance/audit-events",
        headers=headers(),
        params={"company_id": "C1", "limit": 100},
    ).json()
    actions = {item["action"] for item in audits}
    assert "adjustment.reject" in actions
    assert "adjustment.cancel" in actions


def test_schedule_task_runs_multi_company_month_range():
    client = build_client()
    seed_single_employee_schedule(client)
    assert client.post(
        "/api/hr-attendance/companies",
        headers=headers("C2"),
        json={
            "company_id": "C2",
            "company_code": "c2",
            "company_name": "Company C2",
            "feishu_tenant_key": "tenant-c2",
        },
    ).status_code == 201

    created = client.post(
        "/api/hr-attendance/schedule-tasks",
        headers=headers("C1,C2"),
        json={
            "company_ids": ["C1", "C2"],
            "month_from": "2027-01",
            "month_to": "2027-02",
            "scope_type": "ALL",
            "attendance_group_ids": [],
            "employee_ids": [],
            "generation_mode": "FILL_MISSING",
        },
    )
    assert created.status_code == 201
    task_id = created.json()["task_id"]
    detail = client.get(
        f"/api/hr-attendance/schedule-tasks/{task_id}",
        headers=headers("C1,C2"),
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "COMPLETED"
    assert body["total_items"] == 4
    assert body["completed_items"] == 4
    assert body["failed_items"] == 0
    assert len(body["items"]) == 4
    assert all(item["run_id"] for item in body["items"])
    assert body["total_schedules"] == 59

    listed = client.get(
        "/api/hr-attendance/schedule-tasks",
        headers=headers("C1,C2"),
    )
    assert listed.status_code == 200
    assert listed.json()[0]["task_id"] == task_id


def test_calendar_allows_multiple_shift_rules_on_same_date_and_warns_on_overlap():
    client = build_client()
    seed_company(client)
    client.post(
        "/api/hr-attendance/companies/C1/attendance-groups",
        headers=headers(),
        json={"items": [{"attendance_group_id": "office", "group_name": "办公室"}]},
    )
    client.post(
        "/api/hr-attendance/companies/C1/shifts",
        headers=headers(),
        json={
            "items": [
                {"shift_id": "A", "shift_name": "A班"},
                {"shift_id": "B", "shift_name": "B班"},
            ]
        },
    )
    client.post(
        "/api/hr-attendance/companies/C1/employees",
        headers=headers(),
        json={
            "items": [
                {
                    "attendance_employee_id": "emp-a",
                    "employee_name": "甲",
                    "attendance_group_id": "office",
                    "shift_id": "A",
                    "personnel_group_code": "A",
                },
                {
                    "attendance_employee_id": "emp-b",
                    "employee_name": "乙",
                    "attendance_group_id": "office",
                    "shift_id": "B",
                    "personnel_group_code": "B",
                },
            ]
        },
    )

    def create(
        day_type: str,
        name: str,
        shift_id: str | None,
        scope_type: str = "GROUP_SHIFT",
    ):
        return client.post(
            "/api/hr-attendance/companies/C1/calendar",
            headers=headers(),
            json={
                "items": [
                    {
                        "work_date": "2026-01-03",
                        "day_type": day_type,
                        "name": name,
                        "scope_type": scope_type,
                        "scopes": (
                            [{"attendance_group_id": "office", "shift_id": shift_id}]
                            if shift_id
                            else []
                        ),
                    }
                ]
            },
        )

    assert create("STATUTORY_HOLIDAY", "元旦A", "A").status_code == 200
    assert create("MAKEUP_WORKDAY", "元旦B2", "B").status_code == 200
    rows = client.get(
        "/api/hr-attendance/companies/C1/calendar",
        headers=headers(),
    ).json()
    assert {row["name"] for row in rows} == {"元旦A", "元旦B2"}

    assert create("STATUTORY_HOLIDAY", "元旦A-最终", "A").status_code == 200
    rows = client.get(
        "/api/hr-attendance/companies/C1/calendar",
        headers=headers(),
    ).json()
    assert len(rows) == 2
    assert "元旦A-最终" in {row["name"] for row in rows}

    overlap = create("STATUTORY_HOLIDAY", "全公司元旦", None, "COMPANY")
    assert overlap.status_code == 200
    assert overlap.json()["warnings"][0]["overlapping_employee_count"] == 2
