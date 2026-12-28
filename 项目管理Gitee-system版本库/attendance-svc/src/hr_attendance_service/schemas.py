from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class CompanyCreate(StrictModel):
    company_id: str
    company_code: str
    company_name: str
    feishu_tenant_key: str | None = None
    timezone: str = "Asia/Shanghai"


class CompanyRead(CompanyCreate):
    status: str
    created_at: datetime


class ConnectorCreate(StrictModel):
    connector_id: str
    connector_name: str
    app_id: str
    secret_env: str
    capabilities: list[str] = Field(default_factory=lambda: ["attendance_read"])
    is_default: bool = False


class ConnectorUpdate(StrictModel):
    connector_name: str | None = None
    app_id: str | None = None
    secret_env: str | None = None
    secret: str | None = None
    capabilities: list[str] | None = None
    status: Literal["ACTIVE", "DISABLED", "ERROR"] | None = None
    is_default: bool | None = None


class ConnectorRead(ConnectorCreate):
    company_id: str
    status: str
    last_sync_at: datetime | None
    last_error: str | None
    secret_available: bool = False


class AttendanceGroupUpsert(StrictModel):
    attendance_group_id: str
    group_name: str


class ShiftUpsert(StrictModel):
    shift_id: str
    shift_name: str
    rules: dict[str, Any] = Field(default_factory=dict)


class EmployeeUpsert(StrictModel):
    attendance_employee_id: str
    employee_name: str
    department_id: str | None = None
    department_name: str | None = None
    employee_no: str | None = None
    job_title: str | None = None
    gender: Literal["male", "female", "unknown"] | None = None
    open_id: str | None = None
    union_id: str | None = None
    open_id_app_id: str | None = None
    attendance_user_id: str | None = None
    attendance_group_id: str | None = None
    in_attendance: bool = True
    shift_id: str
    personnel_group_code: str
    status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"
    effective_from: date | None = None
    effective_to: date | None = None


class AttendanceGroupBatch(StrictModel):
    items: list[AttendanceGroupUpsert]


class ShiftBatch(StrictModel):
    items: list[ShiftUpsert]


class EmployeeBatch(StrictModel):
    items: list[EmployeeUpsert]


class EmployeeAssignmentUpdate(StrictModel):
    attendance_group_id: str | None = None
    shift_id: str | None = None
    personnel_group_code: str | None = None


class EmployeeProfileUpdate(StrictModel):
    job_title: str | None = Field(default=None, max_length=200)
    gender: Literal["male", "female", "unknown"] | None = None
    department_name: str | None = Field(default=None, max_length=200)
    employee_no: str | None = Field(default=None, max_length=128)

    @field_validator("gender", mode="before")
    @classmethod
    def normalize_gender(cls, value: Any) -> Any:
        if value is None:
            return None
        text = str(value).strip()
        mapping = {
            "男": "male",
            "女": "female",
            "未知": "unknown",
            "male": "male",
            "female": "female",
            "unknown": "unknown",
        }
        if text.lower() in mapping:
            return mapping[text.lower()]
        raise ValueError("gender must be male/female/unknown or 男/女/未知")

    @field_validator("job_title", "department_name", "employee_no")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class RuleDefinition(StrictModel):
    mode: Literal[
        "WEEKLY_PATTERN",
        "CYCLE_PATTERN",
        "EXPLICIT_DATES",
        "DEFAULT_WORKDAY",
    ]
    work_weekdays: list[str] = Field(default_factory=list)
    rest_weekdays: list[str] = Field(default_factory=list)
    cycle_anchor_date: date | None = None
    cycle_days: list[Literal["WORK", "REST"]] = Field(default_factory=list)
    explicit_work_dates: list[date] = Field(default_factory=list)
    explicit_rest_dates: list[date] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_mode(self):
        if self.mode == "WEEKLY_PATTERN" and not (
            self.work_weekdays or self.rest_weekdays
        ):
            raise ValueError("WEEKLY_PATTERN requires work_weekdays or rest_weekdays")
        if self.mode == "CYCLE_PATTERN" and not self.cycle_days:
            raise ValueError("CYCLE_PATTERN requires cycle_days")
        if self.mode == "CYCLE_PATTERN" and not self.cycle_anchor_date:
            raise ValueError("CYCLE_PATTERN requires cycle_anchor_date")
        if self.mode == "EXPLICIT_DATES" and not (
            self.explicit_work_dates or self.explicit_rest_dates
        ):
            raise ValueError("EXPLICIT_DATES requires explicit dates")
        return self


class RuleCreate(StrictModel):
    rule_id: str
    rule_code: str
    rule_name: str
    definition: RuleDefinition
    note: str = ""
    effective_from: date
    effective_to: date | None = None
    status: Literal["DRAFT", "ACTIVE", "INACTIVE"] = "DRAFT"


class RuleRead(RuleCreate):
    company_id: str
    version: int
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


class RuleUpdate(StrictModel):
    rule_code: str | None = None
    rule_name: str | None = None
    definition: RuleDefinition | None = None
    note: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    status: Literal["DRAFT", "ACTIVE", "INACTIVE"] | None = None


class RulePublish(StrictModel):
    effective_from: date | None = None


class BindingCreate(StrictModel):
    binding_id: str
    attendance_group_id: str
    personnel_group_code: str
    shift_id: str
    rule_id: str
    effective_from: date
    effective_to: date | None = None
    priority: int = 100
    note: str = ""


class BindingRead(BindingCreate):
    company_id: str
    status: str
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


class BindingUpdate(StrictModel):
    attendance_group_id: str | None = None
    personnel_group_code: str | None = None
    shift_id: str | None = None
    rule_id: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    priority: int | None = None
    status: Literal["ACTIVE", "INACTIVE"] | None = None
    note: str | None = None


class CalendarScope(StrictModel):
    attendance_group_id: str
    shift_id: str


class CalendarDateUpsert(StrictModel):
    work_date: date
    day_type: Literal[
        "STATUTORY_HOLIDAY",
        "COMPANY_HOLIDAY",
        "MAKEUP_WORKDAY",
    ]
    name: str
    scope_type: Literal["COMPANY", "GROUP_SHIFT"] = "COMPANY"
    scopes: list[CalendarScope] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.scope_type == "GROUP_SHIFT" and not self.scopes:
            raise ValueError("GROUP_SHIFT scope requires at least one scope")
        if self.scope_type == "COMPANY" and self.scopes:
            raise ValueError("COMPANY scope cannot contain group-shift scopes")
        pairs = {
            (item.attendance_group_id, item.shift_id) for item in self.scopes
        }
        if len(pairs) != len(self.scopes):
            raise ValueError("calendar group-shift scopes must be unique")
        return self


class CalendarDateBatch(StrictModel):
    items: list[CalendarDateUpsert]


class CalendarSyncRequest(StrictModel):
    calendar_ids: list[int] = Field(min_length=1)
    target_company_ids: list[str] = Field(min_length=1)


class HolidayUpdateRequest(StrictModel):
    country: Literal["CN"] = "CN"
    year: int = Field(ge=2000, le=2200)


class ManualOverrideCreate(StrictModel):
    override_id: str
    attendance_employee_id: str
    date_from: date
    date_to: date
    target_shift_id: str
    reason: str
    status: Literal["DRAFT", "APPROVED", "REJECTED", "CANCELLED"] = "DRAFT"
    approved_by: str | None = None
    allow_holiday_work: bool = False


class ScheduleGenerateRequest(StrictModel):
    company_id: str
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    employee_ids: list[str] = Field(default_factory=list)


class ScheduleExportRequest(StrictModel):
    company_id: str
    start_month: str | None = Field(
        default=None,
        pattern=r"^\d{4}-\d{2}$",
    )
    end_month: str | None = Field(
        default=None,
        pattern=r"^\d{4}-\d{2}$",
    )
    months: list[str] = Field(default_factory=list, max_length=24)
    employee_ids: list[str] = Field(default_factory=list)
    format: Literal["xlsx", "csv"] = "xlsx"
    export_type: Literal["SYSTEM_INTERNAL", "FEISHU_GENERAL"] = (
        "SYSTEM_INTERNAL"
    )
    include_rest: bool = True

    @model_validator(mode="after")
    def validate_months(self):
        for value in self.months:
            if not re.fullmatch(r"\d{4}-\d{2}", value):
                raise ValueError(f"invalid month: {value}")
        if not self.months and not (self.start_month and self.end_month):
            raise ValueError("months or start_month/end_month is required")
        if self.months and len(set(self.months)) != len(self.months):
            raise ValueError("months must be unique")
        return self


class ScheduleSubmissionRequest(StrictModel):
    company_id: str
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    employee_ids: list[str] = Field(default_factory=list)


class ScheduleSubmitRequest(ScheduleSubmissionRequest):
    submission_id: str


class ScheduleTaskCreate(StrictModel):
    company_ids: list[str] = Field(min_length=1)
    month_from: str = Field(pattern=r"^\d{4}-\d{2}$")
    month_to: str = Field(pattern=r"^\d{4}-\d{2}$")
    scope_type: Literal["ALL", "GROUP", "EMPLOYEE"] = "ALL"
    attendance_group_ids: list[str] = Field(default_factory=list)
    employee_ids: list[str] = Field(default_factory=list)
    generation_mode: Literal["FILL_MISSING", "RECALCULATE"] = "FILL_MISSING"

    @model_validator(mode="after")
    def validate_task_scope(self):
        if self.month_from > self.month_to:
            raise ValueError("month_from must be before or equal to month_to")
        start = int(self.month_from[:4]) * 12 + int(self.month_from[5:])
        end = int(self.month_to[:4]) * 12 + int(self.month_to[5:])
        if end - start + 1 > 13:
            raise ValueError("schedule task range cannot exceed 13 months")
        if len(set(self.company_ids)) != len(self.company_ids):
            raise ValueError("company_ids must be unique")
        if self.scope_type == "GROUP" and not self.attendance_group_ids:
            raise ValueError("GROUP scope requires attendance_group_ids")
        if self.scope_type == "EMPLOYEE" and not self.employee_ids:
            raise ValueError("EMPLOYEE scope requires employee_ids")
        return self


class AuditEventRead(StrictModel):
    audit_id: str
    company_id: str
    portal_tenant_id: str
    portal_uid: str
    operator_name: str
    action: str
    event_kind: str
    object_type: str
    object_id: str
    http_method: str | None
    request_path: str | None
    status_code: int | None
    ip_address: str | None
    duration_ms: int | None
    detail: dict[str, Any]
    request_id: str | None
    created_at: datetime


class ScheduleRunRead(StrictModel):
    run_id: str
    company_id: str
    month: str
    status: str
    employee_count: int
    schedule_count: int
    anomaly_count: int
    anomalies: list[dict[str, Any]]
    generated_by: str
    created_at: datetime
    finished_at: datetime | None


class DailyScheduleRead(StrictModel):
    attendance_employee_id: str
    employee_name: str
    department_id: str | None
    attendance_group_id: str
    personnel_group_code: str
    rule_id: str
    work_date: date
    day_state: Literal["WORK", "REST"]
    shift_id: str
    day_source: str
