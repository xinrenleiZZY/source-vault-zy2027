from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True, slots=True)
class PeriodWindow:
    start_date: date
    end_date: date

    def __post_init__(self) -> None:
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be earlier than start_date")


@dataclass(frozen=True, slots=True)
class EmployeeProfile:
    employee_id: str
    user_id: str
    name: str
    department: str = ""
    department_ids: tuple[str, ...] = ()
    job_title: str = ""
    status: str = ""
    resigned: bool = False
    resign_date: date | None = None


@dataclass(frozen=True, slots=True)
class AttendanceDay:
    company_id: str
    employee_id: str
    work_date: date
    name: str
    department: str
    attendance_group: str
    shift: str = ""
    start_time: str = ""
    start_result: str = ""
    end_time: str = ""
    end_result: str = ""
    expected_hours: Decimal | None = None
    actual_hours: Decimal | None = None
    leave_hours: Decimal | None = None
    overtime_hours: Decimal | None = None
    metrics: dict[str, Decimal | None] = field(default_factory=dict)
    raw_values: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ApprovalMetadata:
    approval_name: str = ""
    created_at: datetime | None = None
    completed_at: datetime | None = None
    department_id: str = ""
    history_approvers: str = ""
    history_handlers: str = ""
    approval_records: str = ""
    current_handlers: str = ""
    approval_nodes: str = ""
    approval_people_count: int | None = None
    approval_duration: str = ""


@dataclass(frozen=True, slots=True)
class LeaveFact:
    company_id: str
    employee_id: str
    instance_code: str
    leave_type: str
    category: str
    start_at: datetime | None
    end_at: datetime | None
    raw_hours: Decimal
    counted_hours: Decimal
    unit: str
    reason: str = ""
    serial_number: str = ""
    status: str = ""
    approval: ApprovalMetadata = field(default_factory=ApprovalMetadata)


@dataclass(frozen=True, slots=True)
class MakeupFact:
    company_id: str
    employee_id: str
    instance_code: str
    remedy_date: date | None = None
    remedy_time: str = ""
    reason: str = ""
    clock_time: str = ""
    punch_no: str = ""
    work_type: str = ""
    serial_number: str = ""
    status: str = ""
    approval: ApprovalMetadata = field(default_factory=ApprovalMetadata)


@dataclass(frozen=True, slots=True)
class OvertimeFact:
    company_id: str
    employee_id: str
    instance_code: str
    overtime_type: str
    day_type: str
    hours: Decimal
    unit: str
    start_at: datetime | None = None
    end_at: datetime | None = None
    reason: str = ""
    serial_number: str = ""
    status: str = ""
    approval: ApprovalMetadata = field(default_factory=ApprovalMetadata)


@dataclass(slots=True)
class PersonSummary:
    company_id: str
    employee_id: str
    name: str
    department: str = ""
    job_title: str = ""
    resigned: bool = False
    attendance_days: int = 0
    expected_hours: Decimal | None = None
    actual_hours: Decimal | None = None
    late_count: int = 0
    late_minutes: int = 0
    late_deduction_hours: Decimal = Decimal("0")
    overtime_hours: Decimal | None = None
    daily_after_18_overtime_hours: Decimal | None = None
    approved_weekend_overtime_hours: Decimal | None = None
    overtime_calculation_source: str = "unavailable"
    rest_day_overtime_hours: Decimal | None = None
    holiday_overtime_hours: Decimal | None = None
    paid_overtime_hours: Decimal | None = None
    comp_overtime_hours: Decimal | None = None
    home_office_overtime_hours: Decimal | None = None
    makeup_count: int = 0
    leave_hours: dict[str, Decimal] = field(default_factory=dict)
    warning_codes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class WorktimeReport:
    company_id: str
    company_name: str
    period: PeriodWindow
    group_names: tuple[str, ...]
    generated_at: datetime
    summaries: tuple[PersonSummary, ...]
    daily_rows: tuple[AttendanceDay, ...]
    leave_facts: tuple[LeaveFact, ...]
    makeup_facts: tuple[MakeupFact, ...]
    overtime_facts: tuple[OvertimeFact, ...]
    source_counts: dict[str, int] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    approval_bindings: dict[str, tuple[str, ...]] = field(default_factory=dict)
    persisted: bool = False
    run_id: str | None = None
    scope_id: str | None = None
    scope_version: int | None = None
    snapshot_ids: tuple[str, ...] = ()

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "company_id": self.company_id,
            "company_name": self.company_name,
            "period": {
                "start_date": self.period.start_date.isoformat(),
                "end_date": self.period.end_date.isoformat(),
            },
            "group_names": list(self.group_names),
            "generated_at": self.generated_at.isoformat(),
            "source_counts": dict(self.source_counts),
            "warnings": list(self.warnings),
            "approval_bindings": {
                key: list(value) for key, value in self.approval_bindings.items()
            },
            "persistence": {
                "persisted": self.persisted,
                "run_id": self.run_id,
                "scope_id": self.scope_id,
                "scope_version": self.scope_version,
                "snapshot_count": len(self.snapshot_ids),
            },
            "summaries": [_summary_dict(item) for item in self.summaries],
        }


def decimal_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    normalized = value.quantize(Decimal("0.01"))
    if normalized == normalized.to_integral():
        return str(normalized.quantize(Decimal("1")))
    return format(normalized.normalize(), "f")


def _summary_dict(item: PersonSummary) -> dict[str, Any]:
    return {
        "company_id": item.company_id,
        "employee_id": item.employee_id,
        "name": item.name,
        "department": item.department,
        "job_title": item.job_title,
        "resigned": item.resigned,
        "attendance_days": item.attendance_days,
        "expected_hours": decimal_text(item.expected_hours),
        "actual_hours": decimal_text(item.actual_hours),
        "late_count": item.late_count,
        "late_minutes": item.late_minutes,
        "late_deduction_hours": decimal_text(item.late_deduction_hours),
        "overtime_hours": decimal_text(item.overtime_hours),
        "daily_after_18_overtime_hours": decimal_text(
            item.daily_after_18_overtime_hours
        ),
        "approved_weekend_overtime_hours": decimal_text(
            item.approved_weekend_overtime_hours
        ),
        "overtime_calculation_source": item.overtime_calculation_source,
        "rest_day_overtime_hours": decimal_text(item.rest_day_overtime_hours),
        "holiday_overtime_hours": decimal_text(item.holiday_overtime_hours),
        "paid_overtime_hours": decimal_text(item.paid_overtime_hours),
        "comp_overtime_hours": decimal_text(item.comp_overtime_hours),
        "home_office_overtime_hours": decimal_text(item.home_office_overtime_hours),
        "makeup_count": item.makeup_count,
        "leave_hours": {
            key: decimal_text(value) for key, value in sorted(item.leave_hours.items())
        },
        "warning_codes": list(item.warning_codes),
    }
