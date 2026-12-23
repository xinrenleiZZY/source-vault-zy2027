from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook
import pytest
from pydantic import ValidationError

from hr_attendance_service.worktime.assembler import build_report, parse_attendance_day
from hr_attendance_service.worktime.export import build_summary_workbook
from hr_attendance_service.worktime.export_batch import build_export_workbook
from hr_attendance_service.worktime.form_parser import (
    build_approval_metadata,
    parse_leave_facts,
    parse_makeup_facts,
)
from hr_attendance_service.worktime.models import (
    ApprovalMetadata,
    AttendanceDay,
    EmployeeProfile,
    LeaveFact,
    MakeupFact,
    OvertimeFact,
    PeriodWindow,
    PersonSummary,
    WorktimeReport,
)
from hr_attendance_service.worktime.router import WorktimeBatchExportRequest
from hr_attendance_service.worktime.rules import (
    calculate_day_policy_overtime,
    calculate_policy_overtime_hours,
    calculate_late_deduction_hours,
    calculate_late_minutes,
    convert_leave_hours,
    normalize_leave_type,
    round_leave_hours,
)
from hr_attendance_service.worktime.source import FeishuWorktimeSource, _job_title_name


def test_late_rules_preserve_grace_and_deduction_rate():
    assert calculate_late_minutes("09:15", "迟到") == 30
    assert calculate_late_minutes("09:15", "正常") == 0
    assert calculate_late_deduction_hours(15) == Decimal("0")
    assert calculate_late_deduction_hours(30) == Decimal("1")
    assert calculate_late_deduction_hours(150) == Decimal("9")


def test_policy_overtime_matches_classified_full_interval_rules():
    assert calculate_policy_overtime_hours("normal", "08:45", "19:59") == Decimal("1")
    assert calculate_policy_overtime_hours("normal", "08:45", "20:00") == Decimal("2")
    assert calculate_policy_overtime_hours("warehouse", "08:45", "19:15") == Decimal("1")
    assert calculate_policy_overtime_hours("warehouse", "08:45", "19:29") == Decimal("1")
    assert calculate_policy_overtime_hours("yiwu", "08:15", "18:20") == Decimal("0")
    assert calculate_policy_overtime_hours("yiwu", "08:15", "18:30") == Decimal("1")
    assert calculate_policy_overtime_hours("yiwu", "08:45", "18:58") == Decimal("0")
    assert calculate_policy_overtime_hours("yiwu", "08:43", "18:58") == Decimal("1")


def test_day_overtime_is_based_on_clock_results_not_weekday():
    assert calculate_day_policy_overtime(
        "normal",
        start_time="08:45",
        start_result="无需打卡(休息)",
        end_time="20:10",
        end_result="无需打卡(休息)",
        source_overtime_missing=True,
    ) == Decimal("2")
    assert calculate_day_policy_overtime(
        "warehouse",
        start_time="08:45",
        start_result="正常",
        end_time="19:30",
        end_result="正常",
        source_overtime_missing=True,
    ) == Decimal("1.5")
    assert calculate_day_policy_overtime(
        "normal",
        start_time="08:45",
        start_result="无需打卡(休息)",
        end_time="20:10",
        end_result="正常",
        source_overtime_missing=False,
    ) == Decimal("0")
    assert calculate_day_policy_overtime(
        "normal",
        start_time="08:45",
        start_result="正常",
        end_time="-",
        end_result="",
        source_overtime_missing=True,
    ) == Decimal("0")


def test_leave_rules_convert_units_and_round_only_sick_personal():
    assert convert_leave_hours("3.5", "HOUR") == Decimal("3.5")
    assert convert_leave_hours("1", "DAY") == Decimal("8")
    assert normalize_leave_type("事假") == "personal"
    assert normalize_leave_type("Annual Leave") == "annual"
    assert round_leave_hours("sick", Decimal("15.5")) == Decimal("16")
    assert round_leave_hours("personal", Decimal("23.5")) == Decimal("24")
    assert round_leave_hours("annual", Decimal("15.5")) == Decimal("15.5")


def test_group_form_parsers_extract_leave_and_makeup():
    leave_form = [
        {
            "name": "说明",
            "type": "leaveGroupV2",
            "value": {
                "name": "事假",
                "interval": "3.5",
                "unit": "HOUR",
                "start": "2026-12-03T08:45:00+08:00",
                "end": "2026-12-03T12:15:00+08:00",
                "reason": "个人事务",
            },
        }
    ]
    leave = parse_leave_facts(
        leave_form,
        company_id="C",
        employee_id="E1",
        instance_code="I1",
        serial_number="S1",
        status="APPROVED",
    )
    assert len(leave) == 1
    assert leave[0].category == "personal"
    assert leave[0].counted_hours == Decimal("3.5")

    makeup_form = [
        {
            "name": "补卡",
            "type": "remedyGroupV2",
            "value": {
                "widgetRemedyGroupV2RemedyDate": {
                    "text": "2026-12-04",
                    "value": 1796313600000,
                },
                "widgetRemedyGroupV2RemedyTime": {"text": "08:45", "value": 31500000},
                "widgetRemedyGroupV2Reason": "忘记打卡",
                "punchNo": 1,
                "workType": 1,
            },
        }
    ]
    makeup = parse_makeup_facts(
        makeup_form,
        company_id="C",
        employee_id="E1",
        instance_code="I2",
        serial_number="S2",
        status="APPROVED",
    )
    assert len(makeup) == 1
    assert makeup[0].remedy_date == date(2026, 12, 4)
    assert makeup[0].remedy_time == "2026-12-04 08:45"
    assert makeup[0].reason == "忘记打卡"
    assert makeup[0].punch_no == "1"


def test_unconfigured_directory_job_title_object_is_not_rendered_as_text():
    assert _job_title_name({"job_title_id": "0"}) == ""
    assert _job_title_name({"job_title_id": "1", "name": "运营"}) == "运营"
    assert _job_title_name("开发") == "开发"
    assert hasattr(FeishuWorktimeSource, "stats_fields")


def test_approval_metadata_maps_times_people_tasks_and_records():
    created = datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc)
    completed = datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc)
    detail = {
        "approval_name": "请假",
        "start_time": str(int(created.timestamp() * 1000)),
        "end_time": str(int(completed.timestamp() * 1000)),
        "department_id": "D1",
        "task_list": [
            {"user_id": "U1", "status": "APPROVED", "node_name": "直属上级"},
            {"user_id": "U2", "status": "PENDING", "node_name": "人事"},
        ],
        "timeline": [
            {"user_id": "E1", "type": "START", "create_time": str(int(created.timestamp() * 1000))},
            {"user_id": "U1", "type": "PASS", "create_time": str(int(completed.timestamp() * 1000))},
        ],
    }
    meta = build_approval_metadata(detail, {"E1": "张三", "U1": "李四", "U2": "王五"})
    assert meta.created_at == created
    assert meta.completed_at == completed
    assert meta.approval_duration == "1h0m0s"
    assert meta.history_approvers == "李四;王五"
    assert meta.history_handlers == "李四"
    assert meta.current_handlers == "王五"
    assert "张三|发起审批" in meta.approval_records


def test_attendance_code_normalization_keeps_missing_overtime_distinct_from_zero():
    raw = {
        "user_id": "E1",
        "name": "测试员工",
        "datas": [
            {"code": "51201", "value": "20261203"},
            {"code": "51203", "value": "办公室考勤"},
            {"code": "51502-1-1", "value": "09:15"},
            {"code": "51503-1-1", "value": "迟到"},
            {"code": "51307", "title": "加班时长", "value": "-"},
        ],
    }
    day = parse_attendance_day("C", raw)
    assert day is not None
    assert day.work_date == date(2026, 12, 3)
    assert day.overtime_hours is None
    assert day.metrics["overtime_total"] is None


def test_report_assembles_rules_and_exports_workbook():
    days = [
        AttendanceDay(
            company_id="C",
            employee_id="E1",
            work_date=date(2026, 12, 1),
            name="张三",
            department="运营部",
            attendance_group="办公室考勤",
            start_time="09:15",
            start_result="迟到",
            actual_hours=Decimal("8"),
            expected_hours=Decimal("8"),
        ),
        AttendanceDay(
            company_id="C",
            employee_id="E1",
            work_date=date(2026, 12, 2),
            name="张三",
            department="运营部",
            attendance_group="办公室考勤",
            start_time="08:45",
            start_result="正常",
            actual_hours=Decimal("8"),
            expected_hours=Decimal("8"),
        ),
        AttendanceDay(
            company_id="C",
            employee_id="E9",
            work_date=date(2026, 12, 1),
            name="未入组",
            department="其他",
            attendance_group="未加入考勤组",
        ),
    ]
    report = build_report(
        company_id="C",
        company_name="测试公司",
        period=PeriodWindow(date(2026, 12, 1), date(2026, 12, 5)),
        group_names=["办公室考勤"],
        group_members={"G1": ["E1"]},
        profiles={
            "E1": EmployeeProfile("E1", "E1", "张三", job_title="运营"),
            "E9": EmployeeProfile("E9", "E9", "未入组"),
        },
        parsed_days=days,
        leave_facts=[
            LeaveFact(
                company_id="C",
                employee_id="E1",
                instance_code="L1",
                leave_type="事假",
                category="personal",
                start_at=datetime(2026, 12, 2, 8, 45),
                end_at=datetime(2026, 12, 2, 12, 45),
                raw_hours=Decimal("4"),
                counted_hours=Decimal("4"),
                unit="HOUR",
                status="APPROVED",
                approval=ApprovalMetadata(
                    approval_name="请假",
                    created_at=datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc),
                    completed_at=datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc),
                    department_id="D1",
                ),
            )
        ],
        makeup_facts=[
            MakeupFact(
                company_id="C",
                employee_id="E1",
                instance_code="M1",
                remedy_time="2026年12月04日 08:45",
                reason="忘记打卡",
                status="APPROVED",
                approval=ApprovalMetadata(
                    approval_name="补卡",
                    created_at=datetime(2026, 12, 2, 1, 0, tzinfo=timezone.utc),
                    completed_at=datetime(2026, 12, 3, 1, 0, tzinfo=timezone.utc),
                    department_id="D1",
                ),
            ),
        ],
        overtime_facts=[
            OvertimeFact(
                company_id="C",
                employee_id="E1",
                instance_code="O1",
                overtime_type="值班",
                day_type="休息日",
                hours=Decimal("3"),
                unit="HOUR",
                start_at=datetime(2026, 12, 5, 9, 0),
                end_at=datetime(2026, 12, 5, 12, 0),
            )
        ],
        approval_bindings={"leave": ["L"], "makeup": ["M"], "overtime": ["O"]},
        generated_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
        source_counts={"stats_person_days": 3},
    )
    assert [item.employee_id for item in report.summaries] == ["E1"]
    person = report.summaries[0]
    assert person.late_minutes == 30
    assert person.late_deduction_hours == Decimal("1")
    assert person.makeup_count == 1
    assert person.leave_hours["personal"] == Decimal("4")
    assert person.home_office_overtime_hours == Decimal("3")
    assert person.approved_weekend_overtime_hours == Decimal("3")
    assert person.daily_after_18_overtime_hours == Decimal("0")
    assert person.overtime_hours == Decimal("0")
    assert person.overtime_calculation_source == "result_based_clock_rule"
    assert person.warning_codes == []

    content = build_summary_workbook([report])
    workbook = load_workbook(BytesIO(content), data_only=True)
    assert workbook.sheetnames == [
        "日度考勤", "2026年12月汇总", "加班", "补卡", "请假", "迟到",
        "请假汇总", "迟到汇总", "补卡汇总", "权限与缺口",
    ]
    summary = workbook["2026年12月汇总"]
    assert summary["A1"].value == "序号"
    assert summary["B2"].value == "职务"
    assert summary["D2"].value == "加班时长 "
    assert summary.max_row == 4
    assert summary["C3"].value == "张三"
    assert workbook["请假"]["D2"].value == "2026-12-01 09:00:00.000000"
    assert workbook["请假"]["E2"].value == "2026-12-01 10:00:00.000000"
    assert workbook["补卡"]["D2"].value == "2026-12-02 09:00:00.000000"
    assert workbook["补卡"]["E2"].value == "2026-12-03 09:00:00.000000"
    assert workbook["补卡"]["S2"].value == "2026年12月04日 08:45"
    assert workbook["补卡"]["T2"].value == "忘记打卡"
    for address in ("A1", "Q4"):
        border = summary[address].border
        assert all(side.style == "thin" and side.color.rgb == "FF000000" for side in (border.left, border.right, border.top, border.bottom))


def test_summary_prefers_api_overtime_and_uses_local_rule_only_as_fallback():
    def day(employee_id: str, name: str, overtime: Decimal | None) -> AttendanceDay:
        return AttendanceDay(
            company_id="C",
            employee_id=employee_id,
            work_date=date(2026, 12, 1),
            name=name,
            department="运营部",
            attendance_group="办公室考勤",
            start_time="08:45",
            start_result="正常",
            end_time="20:10",
            end_result="正常",
            expected_hours=Decimal("8"),
            actual_hours=Decimal("10"),
            overtime_hours=overtime,
            metrics={"overtime_total": overtime},
        )

    report = build_report(
        company_id="C",
        company_name="测试公司",
        period=PeriodWindow(date(2026, 12, 1), date(2026, 12, 1)),
        group_names=["办公室考勤"],
        group_members={"G1": ["E1", "E2"]},
        profiles={
            "E1": EmployeeProfile("E1", "E1", "API口径", job_title="运营"),
            "E2": EmployeeProfile("E2", "E2", "本地兜底"),
        },
        parsed_days=[
            day("E1", "API口径", Decimal("1.5")),
            day("E2", "本地兜底", None),
        ],
        leave_facts=[],
        makeup_facts=[],
        overtime_facts=[],
        approval_bindings={},
        generated_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
        source_counts={},
    )
    by_id = {item.employee_id: item for item in report.summaries}
    assert by_id["E1"].overtime_hours == Decimal("1.5")
    assert by_id["E1"].overtime_calculation_source == "feishu_api"
    assert by_id["E1"].daily_after_18_overtime_hours == Decimal("2")
    assert by_id["E2"].overtime_hours == Decimal("2")
    assert by_id["E2"].daily_after_18_overtime_hours == Decimal("2")
    assert by_id["E2"].approved_weekend_overtime_hours is None
    assert by_id["E2"].overtime_calculation_source == "result_based_clock_rule"
    assert by_id["E2"].warning_codes == []

    workbook = load_workbook(BytesIO(build_summary_workbook([report])), data_only=True)
    summary = workbook["2026年12月汇总"]
    assert all(summary.cell(row, 5).value is None for row in (3, 4))


def test_multi_company_and_single_sheet_export():
    person = PersonSummary(company_id="C1", employee_id="E1", name="张三")
    report = WorktimeReport(
        company_id="C1",
        company_name="甲公司",
        period=PeriodWindow(date(2026, 12, 1), date(2026, 12, 15)),
        group_names=("办公室考勤",),
        generated_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
        summaries=(person,),
        daily_rows=(),
        leave_facts=(),
        makeup_facts=(),
        overtime_facts=(),
    )
    second = replace(report, company_id="C2", company_name="乙公司")

    merged = load_workbook(BytesIO(build_export_workbook([report, second])))
    assert merged.sheetnames == [
        "日度考勤",
        "月度汇总",
        "加班",
        "补卡",
        "请假",
        "迟到",
        "请假汇总",
        "迟到汇总",
        "补卡汇总",
        "权限与缺口",
    ]
    assert merged["月度汇总"]["A1"].value == "公司"
    assert merged["月度汇总"]["A2"].value == "甲公司"
    assert merged["月度汇总"]["A3"].value == "乙公司"
    assert merged["加班"]["A1"].value == "公司"
    merged_border = merged["月度汇总"]["A1"].border
    assert all(
        side.style == "thin" and side.color.rgb == "FF000000"
        for side in (
            merged_border.left,
            merged_border.right,
            merged_border.top,
            merged_border.bottom,
        )
    )

    overtime = load_workbook(
        BytesIO(build_export_workbook([report, second], "overtime"))
    )
    assert overtime.sheetnames == ["加班"]
    assert overtime["加班"]["A1"].value == "公司"

    single_leave = load_workbook(
        BytesIO(build_export_workbook([report], "leave"))
    )
    assert single_leave.sheetnames == ["请假"]
    assert single_leave["请假"]["A1"].value == "申请编号"
    with pytest.raises(ValidationError):
        WorktimeBatchExportRequest(
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 15),
            sheet="unknown",
        )
