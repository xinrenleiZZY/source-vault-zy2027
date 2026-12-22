from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppConfig(StrictModel):
    schema_version: str
    timezone: str
    week_start: Literal["MONDAY"]
    cycle_anchor_monday: date
    default_mode: Literal["DRY_RUN", "EXPORT"]
    output_root: str
    template_root: str
    strict_validation: bool = True
    personnel_name_format: str = "{name}-{shift_display}-{company_short}"
    personnel_name_formats_by_company: dict[str, str] = Field(default_factory=dict)
    test_employee_ids: list[str] = Field(default_factory=list)


class Company(StrictModel):
    company_id: str
    name: str
    short_name: str
    status: Literal["ACTIVE", "INACTIVE"]


class CompanyDocument(StrictModel):
    schema_version: str
    companies: list[Company]


class Department(StrictModel):
    department_id: str
    company_id: str
    name: str
    parent_department_id: str | None = None
    department_path: str
    status: Literal["ACTIVE", "INACTIVE"]


class DepartmentDocument(StrictModel):
    schema_version: str
    departments: list[Department]


class EmployeeRulePeriod(StrictModel):
    rule_profile: str
    effective_from: date
    effective_to: date | None = None
    fixed_shift_code: str | None = None
    reason: str | None = None


class Employee(StrictModel):
    employee_id: str
    uid: str | None
    open_id: str | None = None
    union_id: str | None = None
    feishu_user_id: str | None = None
    feishu_user_id_type: str | None = None
    basic_batch_user_id: str | None = None
    employee_no: str | None
    name: str
    company_id: str
    department_id: str
    company_department_text: str
    template_name_text: str
    source_shift: str
    actual_shift_category: str
    rule_profile: str
    fixed_shift_code: str | None
    attendance_template_id: str | None
    attendance_group_type: str | None
    schedule_group: Literal[
        "NORMAL_SHIFT",
        "SPECIAL_SHIFT",
    ]
    schedule_status: Literal["SCHEDULABLE", "UNASSIGNED", "PENDING_RULE"]
    status: Literal["ACTIVE", "INACTIVE"]
    effective_from: date
    effective_to: date | None = None
    rule_periods: list[EmployeeRulePeriod] = Field(default_factory=list)


class EmployeeDocument(StrictModel):
    schema_version: str
    source_version: str
    employees: list[Employee]


class BreakRange(StrictModel):
    start_time: str
    end_time: str


class Shift(StrictModel):
    shift_code: str
    template_name: str | None
    display_name: str
    category: Literal["NORMAL", "SPECIAL", "REST"] = "NORMAL"
    start_time: str | None = None
    end_time: str | None = None
    break_ranges: list[BreakRange] = Field(default_factory=list)
    cross_day: bool = False
    is_rest: bool = False
    flexible: bool = False
    scopes: list[str] = Field(default_factory=list)


class ShiftDocument(StrictModel):
    schema_version: str
    shifts: list[Shift]


class WeekPattern(StrictModel):
    week_start: Literal["MONDAY"]
    anchor_monday: date
    week_types: list[str]


class RuleProfile(StrictModel):
    profile_code: str
    mode: Literal[
        "OFFICE_CYCLE",
        "WEEKLY_REST",
        "WEEKLY_PARITY_REST",
        "EXPLICIT_REST_DATES",
        "WEEKLY_PATTERN",
        "CYCLE_PATTERN",
        "DEFAULT_WORKDAY",
        "PENDING",
    ]
    attendance_group_type: str
    schedule_group: Literal[
        "NORMAL_SHIFT",
        "SPECIAL_SHIFT",
    ] = "NORMAL_SHIFT"
    fixed_shift_code: str | None = None
    shift_rotation: Literal["FIXED", "ROTATING"] = "FIXED"
    phase_offset: int = 0
    sunday: str | None = None
    saturday_rule: str | None = None
    rest_weekday: str | None = None
    rest_weekdays: list[str] = Field(default_factory=list)
    work_weekdays: list[str] = Field(default_factory=list)
    extra_rest_weekday: str | None = None
    extra_rest_week_parity: int | None = None
    cycle_anchor_date: date | None = None
    cycle_days: list[Literal["WORK", "REST"]] = Field(default_factory=list)
    explicit_work_dates: list[date] = Field(default_factory=list)
    explicit_rest_dates: list[date] = Field(default_factory=list)
    effective_from: date | None = None
    effective_to: date | None = None
    rest_rule_reference: str | None = None
    status: Literal["ACTIVE", "PENDING"] = "ACTIVE"
    note: str | None = None


class RuleDocument(StrictModel):
    schema_version: str
    week_pattern: WeekPattern
    rule_profiles: list[RuleProfile]


class HolidayDay(StrictModel):
    date: date
    day_type: Literal[
        "STATUTORY_HOLIDAY",
        "COMPANY_HOLIDAY",
        "MAKEUP_WORKDAY",
    ]
    name: str
    applies_to: list[str] = Field(default_factory=lambda: ["ALL"])


class HolidayDocument(StrictModel):
    schema_version: str
    calendar_version: str
    days: list[HolidayDay]


class ManualOverride(StrictModel):
    override_id: str
    employee_id: str
    date_from: date
    date_to: date
    target_shift_code: str
    reason: str
    status: Literal["DRAFT", "APPROVED", "REJECTED", "CANCELLED"]
    created_by: str
    created_at: datetime
    allow_holiday_work: bool = False


class OverrideDocument(StrictModel):
    schema_version: str
    overrides: list[ManualOverride] = Field(default_factory=list)


class TemplateLayout(StrictModel):
    main_sheet: str = "排班表"
    dictionary_sheet: str = "sheet2"
    title_cell: str = "A1"
    shift_info_cell: str = "A3"
    header_row: int = 4
    data_start_row: int = 5
    uid_column: str = "A"
    department_column: str = "B"
    employee_no_column: str = "C"
    name_column: str = "D"
    date_start_column: str = "E"
    not_in_group_strategy: Literal["BLANK_PRESERVE_ROW"] = "BLANK_PRESERVE_ROW"
    allowed_values_range: str = "sheet2!A2:A20"


class ExportTemplate(StrictModel):
    template_id: str
    company_id: str
    attendance_group_type: str
    title: str
    template_path: str
    template_sha256: str
    allowed_values: list[str]
    layout: TemplateLayout


class TemplateDocument(StrictModel):
    schema_version: str
    templates: list[ExportTemplate]


class Assignment(StrictModel):
    employee_id: str
    work_date: date
    company_id: str
    attendance_template_id: str | None
    attendance_group_type: str | None
    schedule_group: str | None
    shift_category: Literal["NORMAL", "SPECIAL", "REST"] | None
    rule_profile: str
    shift_code: str | None
    cell_state: Literal["SHIFT", "REST", "NOT_IN_GROUP", "ERROR"]
    week_type: str | None
    day_source: Literal[
        "BASE_RULE",
        "HOLIDAY_OVERRIDE",
        "MAKEUP_OVERRIDE",
        "COMPANY_SPECIAL_OVERRIDE",
        "MANUAL_OVERRIDE",
        "NOT_IN_GROUP",
        "ERROR",
    ]
    holiday_code: str | None = None
    override_id: str | None = None
    export_value: str | None = None


class ValidationIssue(StrictModel):
    code: str
    severity: Literal["ERROR", "WARNING", "INFO"]
    message: str
    entity_type: str | None = None
    entity_id: str | None = None
    work_date: date | None = None
    template_id: str | None = None
    field: str | None = None


@dataclass(slots=True)
class DataBundle:
    config: AppConfig
    companies: CompanyDocument
    departments: DepartmentDocument
    employees: EmployeeDocument
    shifts: ShiftDocument
    rules: RuleDocument
    holidays: HolidayDocument
    overrides: OverrideDocument
    templates: TemplateDocument
    source_manifest: dict
