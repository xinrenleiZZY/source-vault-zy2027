from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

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
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def _uuid() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WorktimeRawSnapshot(Base):
    __tablename__ = "worktime_raw_snapshot"

    snapshot_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    period_start: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date] = mapped_column(Date, index=True)
    source_type: Mapped[str] = mapped_column(String(64), index=True)
    source_key: Mapped[str] = mapped_column(String(160), default="", index=True)
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    response_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    payload_sha256: Mapped[str] = mapped_column(String(64), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "period_start",
            "period_end",
            "source_type",
            "source_key",
            "payload_sha256",
            name="uq_worktime_snapshot_payload",
        ),
        Index(
            "ix_worktime_snapshot_period",
            "company_id",
            "period_start",
            "period_end",
            "source_type",
        ),
    )


class WorktimeMonthlyScope(Base):
    __tablename__ = "worktime_monthly_scope"

    scope_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    effective_month: Mapped[date] = mapped_column(Date, index=True)
    scope_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    group_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    group_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    members: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    member_count: Mapped[int] = mapped_column(Integer, default=0)
    scope_sha256: Mapped[str] = mapped_column(String(64), index=True)
    source_snapshot_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    locked: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "effective_month",
            "scope_version",
            name="uq_worktime_scope_month_version",
        ),
        Index(
            "ix_worktime_scope_company_effective",
            "company_id",
            "effective_month",
            "status",
        ),
    )


class WorktimeApprovalBinding(Base):
    __tablename__ = "worktime_approval_binding"

    binding_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(32), index=True)
    approval_code: Mapped[str] = mapped_column(String(160), index=True)
    definition_name: Mapped[str] = mapped_column(String(200), default="")
    widget_mapping: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "category",
            "approval_code",
            name="uq_worktime_approval_binding",
        ),
    )


class WorktimeRuleSet(Base):
    __tablename__ = "worktime_rule_set"

    rule_set_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    company_id: Mapped[str | None] = mapped_column(String(64), index=True)
    rule_code: Mapped[str] = mapped_column(String(80), index=True)
    version: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    effective_from: Mapped[date] = mapped_column(Date, index=True)
    effective_to: Mapped[date | None] = mapped_column(Date)
    rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str | None] = mapped_column(String(128))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "rule_code",
            "version",
            name="uq_worktime_rule_version",
        ),
    )


class WorktimeCalculationRun(Base):
    __tablename__ = "worktime_calculation_run"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    period_start: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date] = mapped_column(Date, index=True)
    scope_id: Mapped[str | None] = mapped_column(
        ForeignKey("worktime_monthly_scope.scope_id"),
        index=True,
    )
    rule_set_id: Mapped[str | None] = mapped_column(
        ForeignKey("worktime_rule_set.rule_set_id"),
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), default="RUNNING", index=True)
    source_snapshot_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_counts: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_by: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_worktime_run_company_period",
            "company_id",
            "period_start",
            "period_end",
            "status",
        ),
    )


class WorktimePersonResult(Base):
    __tablename__ = "worktime_person_result"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("worktime_calculation_run.run_id"),
        index=True,
    )
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    employee_id: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(200))
    department: Mapped[str] = mapped_column(String(200), default="")
    job_title: Mapped[str] = mapped_column(String(200), default="")
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    warning_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "employee_id",
            name="uq_worktime_result_run_employee",
        ),
    )


class WorktimeResultSheet(Base):
    __tablename__ = "worktime_result_sheet"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("worktime_calculation_run.run_id"),
        index=True,
    )
    sheet_key: Mapped[str] = mapped_column(String(40), index=True)
    schema_version: Mapped[str] = mapped_column(String(32), default="v1")
    columns: Mapped[list[str]] = mapped_column(JSON, default=list)
    rows: Mapped[list[list[Any]]] = mapped_column(JSON, default=list)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    __table_args__ = (
        UniqueConstraint("run_id", "sheet_key", name="uq_worktime_sheet_run_key"),
    )


class WorktimeSchedulerRun(Base):
    __tablename__ = "worktime_scheduler_run"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_type: Mapped[str] = mapped_column(String(40), index=True)
    trigger_type: Mapped[str] = mapped_column(String(24), default="SCHEDULED", index=True)
    company_id: Mapped[str | None] = mapped_column(String(64), index=True)
    schedule_key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_start: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    company_count: Mapped[int] = mapped_column(Integer, default=0)
    previous_people: Mapped[int] = mapped_column(Integer, default=0)
    current_people: Mapped[int] = mapped_column(Integer, default=0)
    added_people: Mapped[int] = mapped_column(Integer, default=0)
    removed_people: Mapped[int] = mapped_column(Integer, default=0)
    changed_people: Mapped[int] = mapped_column(Integer, default=0)
    details: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(128), default="worktime-scheduler")
    operator_uid: Mapped[str | None] = mapped_column(String(128))
    operator_name: Mapped[str | None] = mapped_column(String(200))
