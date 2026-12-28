from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AttendanceCompany(Base):
    __tablename__ = "attendance_company"

    company_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    company_name: Mapped[str] = mapped_column(String(200))
    feishu_tenant_key: Mapped[str | None] = mapped_column(String(128))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class FeishuConnector(Base):
    __tablename__ = "feishu_connector"

    connector_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_company.company_id"),
        index=True,
    )
    connector_name: Mapped[str] = mapped_column(String(120))
    app_id: Mapped[str] = mapped_column(String(120))
    secret_env: Mapped[str] = mapped_column(String(120))
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    __table_args__ = (
        UniqueConstraint("company_id", "app_id", name="uq_connector_company_app"),
    )


class FeishuSyncJob(Base):
    __tablename__ = "feishu_sync_job"

    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    connector_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    created_by: Mapped[str | None] = mapped_column(String(128))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index(
            "uq_feishu_sync_running_company",
            "company_id",
            unique=True,
            postgresql_where=text("status = 'RUNNING'"),
            sqlite_where=text("status = 'RUNNING'"),
        ),
        Index(
            "ix_feishu_sync_company_started",
            "company_id",
            "started_at",
        ),
    )


class AttendanceGroupSnapshot(Base):
    __tablename__ = "attendance_group_snapshot"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    attendance_group_id: Mapped[str] = mapped_column(String(128))
    group_name: Mapped[str] = mapped_column(String(200))
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "attendance_group_id",
            name="uq_group_company_external",
        ),
    )


class ShiftSnapshot(Base):
    __tablename__ = "shift_snapshot"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    shift_id: Mapped[str] = mapped_column(String(128))
    shift_name: Mapped[str] = mapped_column(String(200))
    rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    __table_args__ = (
        UniqueConstraint("company_id", "shift_id", name="uq_shift_company_external"),
    )


class AttendanceGroupShiftSnapshot(Base):
    __tablename__ = "attendance_group_shift_snapshot"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    attendance_group_id: Mapped[str] = mapped_column(String(128), index=True)
    shift_id: Mapped[str] = mapped_column(String(128), index=True)
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "attendance_group_id",
            "shift_id",
            name="uq_group_shift_company",
        ),
    )


class EmployeeSnapshot(Base):
    __tablename__ = "employee_snapshot"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    attendance_employee_id: Mapped[str] = mapped_column(String(128))
    employee_name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str | None] = mapped_column(String(128))
    department_name: Mapped[str | None] = mapped_column(String(200))
    employee_no: Mapped[str | None] = mapped_column(String(128))
    job_title: Mapped[str | None] = mapped_column(String(200))
    gender: Mapped[str | None] = mapped_column(String(16))
    open_id: Mapped[str | None] = mapped_column(String(128))
    union_id: Mapped[str | None] = mapped_column(String(128))
    open_id_app_id: Mapped[str | None] = mapped_column(String(120))
    identity_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    attendance_user_id: Mapped[str | None] = mapped_column(String(128))
    attendance_group_id: Mapped[str | None] = mapped_column(
        String(128),
        index=True,
    )
    in_attendance: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        index=True,
    )
    shift_id: Mapped[str] = mapped_column(String(128), index=True)
    personnel_group_code: Mapped[str] = mapped_column(String(120), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "attendance_employee_id",
            name="uq_employee_company_external",
        ),
        Index(
            "ix_employee_rule_lookup",
            "company_id",
            "attendance_group_id",
            "personnel_group_code",
            "shift_id",
        ),
    )


class ScheduleRule(Base):
    __tablename__ = "schedule_rule"

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    rule_code: Mapped[str] = mapped_column(String(120))
    rule_name: Mapped[str] = mapped_column(String(200))
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    note: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT")
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    updated_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    __table_args__ = (
        UniqueConstraint("company_id", "rule_code", name="uq_rule_company_code"),
        UniqueConstraint("company_id", "rule_name", name="uq_rule_company_name"),
    )


class RuleBinding(Base):
    __tablename__ = "rule_binding"

    binding_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    attendance_group_id: Mapped[str] = mapped_column(String(128))
    personnel_group_code: Mapped[str] = mapped_column(String(120))
    shift_id: Mapped[str] = mapped_column(String(128))
    rule_id: Mapped[str] = mapped_column(ForeignKey("schedule_rule.rule_id"))
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(120), default="")
    updated_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    __table_args__ = (
        Index(
            "ix_binding_lookup",
            "company_id",
            "attendance_group_id",
            "personnel_group_code",
            "shift_id",
        ),
    )


class CompanyCalendarDate(Base):
    __tablename__ = "company_calendar_date"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    work_date: Mapped[date] = mapped_column(Date)
    day_type: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    scope_type: Mapped[str] = mapped_column(String(32), default="COMPANY")
    scopes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    __table_args__ = (
        Index("ix_calendar_company_date", "company_id", "work_date"),
    )


class ManualScheduleOverride(Base):
    __tablename__ = "manual_schedule_override"

    override_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    attendance_employee_id: Mapped[str] = mapped_column(String(128), index=True)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    target_shift_id: Mapped[str] = mapped_column(String(128))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    created_by: Mapped[str] = mapped_column(String(120))
    approved_by: Mapped[str | None] = mapped_column(String(120))
    allow_holiday_work: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScheduleGenerationRun(Base):
    __tablename__ = "schedule_generation_run"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    month: Mapped[str] = mapped_column(String(7), index=True)
    status: Mapped[str] = mapped_column(String(32), default="RUNNING")
    employee_count: Mapped[int] = mapped_column(Integer, default=0)
    schedule_count: Mapped[int] = mapped_column(Integer, default=0)
    anomaly_count: Mapped[int] = mapped_column(Integer, default=0)
    anomalies: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    generated_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DailySchedule(Base):
    __tablename__ = "daily_schedule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("schedule_generation_run.run_id"),
        index=True,
    )
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    attendance_employee_id: Mapped[str] = mapped_column(String(128), index=True)
    employee_name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str | None] = mapped_column(String(128))
    attendance_group_id: Mapped[str] = mapped_column(String(128))
    personnel_group_code: Mapped[str] = mapped_column(String(120))
    rule_id: Mapped[str] = mapped_column(String(64))
    work_date: Mapped[date] = mapped_column(Date, index=True)
    day_state: Mapped[str] = mapped_column(String(16))
    shift_id: Mapped[str] = mapped_column(String(128))
    day_source: Mapped[str] = mapped_column(String(40))

    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "attendance_employee_id",
            "work_date",
            name="uq_daily_schedule_run_employee_date",
        ),
    )


class AuditEvent(Base):
    __tablename__ = "audit_event"

    audit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    portal_tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    portal_uid: Mapped[str] = mapped_column(String(64), index=True)
    operator_name: Mapped[str] = mapped_column(String(200), default="")
    action: Mapped[str] = mapped_column(String(120), index=True)
    event_kind: Mapped[str] = mapped_column(
        String(32),
        default="BUSINESS",
        index=True,
    )
    object_type: Mapped[str] = mapped_column(String(120))
    object_id: Mapped[str] = mapped_column(String(128))
    http_method: Mapped[str | None] = mapped_column(String(16))
    request_path: Mapped[str | None] = mapped_column(String(500))
    status_code: Mapped[int | None] = mapped_column(Integer)
    ip_address: Mapped[str | None] = mapped_column(String(128))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    request_id: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )


class ScheduleSubmission(Base):
    __tablename__ = "schedule_submission"

    submission_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    month: Mapped[str] = mapped_column(String(7), index=True)
    run_id: Mapped[str | None] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(32), default="DRY_RUN")
    status: Mapped[str] = mapped_column(String(32), index=True)
    employee_count: Mapped[int] = mapped_column(Integer, default=0)
    schedule_count: Mapped[int] = mapped_column(Integer, default=0)
    work_count: Mapped[int] = mapped_column(Integer, default=0)
    rest_count: Mapped[int] = mapped_column(Integer, default=0)
    operator_user_id: Mapped[str | None] = mapped_column(String(128))
    operator_name: Mapped[str | None] = mapped_column(String(200))
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    preview: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    write_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(120))
    created_by_name: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class ScheduleApprover(Base):
    __tablename__ = "schedule_approver"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str] = mapped_column(String(128))
    user_name: Mapped[str] = mapped_column(String(200))
    group_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    group_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_connector_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "user_id",
            name="uq_schedule_approver_company_user",
        ),
    )


class ScheduleTask(Base):
    __tablename__ = "schedule_task"

    task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    month_from: Mapped[str] = mapped_column(String(7))
    month_to: Mapped[str] = mapped_column(String(7))
    scope_type: Mapped[str] = mapped_column(String(32), default="ALL")
    attendance_group_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    employee_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    generation_mode: Mapped[str] = mapped_column(
        String(32),
        default="FILL_MISSING",
    )
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", index=True)
    total_companies: Mapped[int] = mapped_column(Integer, default=0)
    total_months: Mapped[int] = mapped_column(Integer, default=0)
    total_items: Mapped[int] = mapped_column(Integer, default=0)
    completed_items: Mapped[int] = mapped_column(Integer, default=0)
    skipped_items: Mapped[int] = mapped_column(Integer, default=0)
    failed_items: Mapped[int] = mapped_column(Integer, default=0)
    total_employees: Mapped[int] = mapped_column(Integer, default=0)
    total_schedules: Mapped[int] = mapped_column(Integer, default=0)
    total_anomalies: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(String(120))
    created_by_name: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScheduleTaskItem(Base):
    __tablename__ = "schedule_task_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(
        ForeignKey("schedule_task.task_id"),
        index=True,
    )
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    month: Mapped[str] = mapped_column(String(7), index=True)
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", index=True)
    employee_count: Mapped[int] = mapped_column(Integer, default=0)
    schedule_count: Mapped[int] = mapped_column(Integer, default=0)
    anomaly_count: Mapped[int] = mapped_column(Integer, default=0)
    run_id: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    skipped_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint(
            "task_id",
            "company_id",
            "month",
            name="uq_schedule_task_item_company_month",
        ),
    )
