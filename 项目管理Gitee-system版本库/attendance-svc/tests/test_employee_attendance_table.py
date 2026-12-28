from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi.testclient import TestClient

from hr_attendance_service.app import create_app
from hr_attendance_service.config import Settings
from hr_attendance_service.migrations import upgrade_database
from hr_attendance_service.models import AttendanceCompany, EmployeeSnapshot
from hr_attendance_service.worktime.db_models import (
    WorktimeCalculationRun,
    WorktimePersonResult,
    WorktimeResultSheet,
)
from hr_attendance_service.worktime.export import DAILY_HEADERS


def _headers(
    permission: str = "attendance:employee-attendance:read",
) -> dict[str, str]:
    return {
        "Authorization": "Bearer test-token",
        "x-portal-uid": "hr-user",
        "x-portal-tenant-id": "tenant-1",
        "x-portal-name": "hr-user",
        "x-portal-permissions": permission,
        "x-allowed-company-ids": "C1",
    }


def _daily_row(
    *,
    name: str,
    department: str,
    work_date: str,
    start_result: str,
    makeup_count: int | None = None,
    late_count: int | None = None,
) -> list[object | None]:
    row: list[object | None] = [None] * len(DAILY_HEADERS)
    row[0] = name
    row[1] = department
    row[2] = work_date
    row[3] = "星期一"
    row[4] = "A班 08:45-18:00" if "无需打卡" not in start_result else "-"
    row[5] = "08:46" if "正常" in start_result else "-"
    row[6] = start_result
    row[7] = "18:05" if "正常" in start_result else "-"
    row[19] = makeup_count
    row[20] = late_count
    return row


def _leave_row(
    *,
    name: str,
    department: str,
    start_at: str,
    end_at: str,
    status: str = "已同意",
    leave_type: str = "年假",
    hours: int = 8,
) -> list[object | None]:
    row: list[object | None] = [None] * 40
    row[0] = "LEAVE-001"
    row[1] = "请假"
    row[2] = status
    row[6] = "user-1"
    row[7] = name
    row[8] = department
    row[18] = leave_type
    row[19] = start_at
    row[20] = end_at
    row[21] = hours
    row[22] = hours
    row[23] = "测试审批"
    row[37] = leave_type
    row[38] = name
    row[39] = hours
    return row


def test_employee_attendance_table_uses_latest_run_and_filters_range():
    app = create_app(
        Settings(
            database_url="sqlite+pysqlite:///:memory:",
            service_token="test-token",
            connector_sync_enabled=False,
        )
    )
    with app.state.database.engine.begin() as connection:
        upgrade_database(connection)
    name = "张三-设计A班-测试公司"
    with app.state.database.session_factory() as session:
        session.add(
            AttendanceCompany(
                company_id="C1",
                company_code="C1",
                company_name="测试公司",
            )
        )
        session.add(
            EmployeeSnapshot(
                company_id="C1",
                attendance_employee_id="open-1",
                attendance_user_id="user-1",
                employee_name="张三",
                department_id="dept-1",
                department_name="开发部",
                employee_no="EMP-001",
                attendance_group_id="group-1",
                in_attendance=True,
                shift_id="shift-1",
                personnel_group_code="G1",
                status="ACTIVE",
            )
        )
        session.add(
            WorktimeCalculationRun(
                run_id="run-old",
                company_id="C1",
                period_start=date(2026, 12, 1),
                period_end=date(2026, 12, 31),
                status="COMPLETED",
                created_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
            )
        )
        session.add(
            WorktimeCalculationRun(
                run_id="run-new",
                company_id="C1",
                period_start=date(2026, 12, 1),
                period_end=date(2026, 12, 31),
                status="COMPLETED",
                created_at=datetime(2026, 12, 22, tzinfo=timezone.utc),
            )
        )
        for run_id in ("run-old", "run-new"):
            session.add(
                WorktimePersonResult(
                    run_id=run_id,
                    company_id="C1",
                    employee_id="user-1",
                    name=name,
                    department="开发部",
                )
            )
        session.add(
            WorktimeResultSheet(
                run_id="run-old",
                sheet_key="daily",
                columns=list(DAILY_HEADERS),
                rows=[
                    _daily_row(
                        name=name,
                        department="开发部",
                        work_date="2026-12-09",
                        start_result="迟到",
                        late_count=1,
                    ),
                    _daily_row(
                        name=name,
                        department="开发部",
                        work_date="2026-12-10",
                        start_result="迟到",
                        late_count=1,
                    ),
                ],
                row_count=2,
                checksum="old",
            )
        )
        session.add(
            WorktimeResultSheet(
                run_id="run-new",
                sheet_key="daily",
                columns=list(DAILY_HEADERS),
                rows=[
                    _daily_row(
                        name=name,
                        department="开发部",
                        work_date="2026-12-10",
                        start_result="正常(补卡通过)",
                        makeup_count=1,
                    ),
                    _daily_row(
                        name=name,
                        department="开发部",
                        work_date="2026-12-11",
                        start_result="无需打卡(请假)",
                    ),
                ],
                row_count=2,
                checksum="new",
            )
        )
        session.add(
            WorktimeResultSheet(
                run_id="run-new",
                sheet_key="leave",
                columns=["请假审批"],
                rows=[
                    _leave_row(
                        name="张三",
                        department="开发部",
                        start_at="2026-12-11T00:00:00+08:00",
                        end_at="2026-12-12T00:00:00+08:00",
                    ),
                    _leave_row(
                        name="张三",
                        department="开发部",
                        start_at="2026-12-12T00:00:00+08:00",
                        end_at="2026-12-13T00:00:00+08:00",
                    ),
                    _leave_row(
                        name="张三",
                        department="开发部",
                        start_at="2026-12-13T00:00:00+08:00",
                        end_at="2026-12-14T00:00:00+08:00",
                        status="审批中",
                    ),
                ],
                row_count=3,
                checksum="leave",
            )
        )
        session.commit()

    with TestClient(app) as client:
        response = client.get(
            "/api/hr-attendance/employee-attendance",
            params={
                "company_id": "C1",
                "start_date": "2026-12-09",
                "end_date": "2026-12-12",
            },
            headers=_headers(),
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["company_name"] == "测试公司"
        assert payload["columns"] == list(DAILY_HEADERS)
        assert payload["total"] == 4
        assert payload["source_runs"] == ["run-new", "run-old"]
        assert [row["values"][2] for row in payload["rows"]] == [
            "2026-12-12",
            "2026-12-11",
            "2026-12-10",
            "2026-12-09",
        ]
        assert payload["rows"][0]["employee_no"] == "EMP-001"
        assert payload["rows"][0]["values"][6] == "请假(年假 · 8h · 已审批)"
        assert payload["rows"][0]["values"][35] == 1
        assert (
            payload["rows"][1]["values"][6]
            == "无需打卡(请假：年假 · 8h · 已审批)"
        )
        assert payload["rows"][1]["values"][35] == 1
        assert payload["rows"][2]["values"][6] == "正常(补卡通过)"
        assert payload["rows"][3]["values"][6] == "迟到"

        detail = client.get(
            "/api/hr-attendance/companies/C1/employees/open-1",
            params={
                "start_date": "2026-12-09",
                "end_date": "2026-12-12",
            },
            headers=_headers("attendance:employee:read"),
        )
        assert detail.status_code == 200
        detail_daily = detail.json()["worktime"]["daily_rows"]
        assert [row[2] for row in detail_daily] == [
            "2026-12-12",
            "2026-12-11",
            "2026-12-10",
        ]
        assert detail_daily[0][6] == "请假(年假 · 8h · 已审批)"
        assert detail_daily[0][35] == 1
        assert (
            detail_daily[1][6]
            == "无需打卡(请假：年假 · 8h · 已审批)"
        )

        invalid = client.get(
            "/api/hr-attendance/employee-attendance",
            params={
                "company_id": "C1",
                "start_date": "2026-12-12",
                "end_date": "2026-12-09",
            },
            headers=_headers(),
        )
        assert invalid.status_code == 400

        forbidden = client.get(
            "/api/hr-attendance/employee-attendance",
            params={
                "company_id": "C1",
                "start_date": "2026-12-09",
                "end_date": "2026-12-12",
            },
            headers=_headers("attendance:employee:read"),
        )
        assert forbidden.status_code == 403
