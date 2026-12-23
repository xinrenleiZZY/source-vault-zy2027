from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db_models import (
    WorktimeApprovalBinding,
    WorktimeCalculationRun,
    WorktimeMonthlyScope,
    WorktimePersonResult,
    WorktimeRawSnapshot,
    WorktimeResultSheet,
    WorktimeRuleSet,
)
from .models import WorktimeReport


def stable_sha256(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def record_raw_snapshot(
    session: Session,
    *,
    company_id: str,
    period_start: date,
    period_end: date,
    source_type: str,
    source_key: str = "",
    request_payload: dict[str, Any] | None = None,
    response_payload: dict[str, Any] | None = None,
    fetched_at: datetime | None = None,
) -> tuple[WorktimeRawSnapshot, bool]:
    request = request_payload or {}
    response = response_payload or {}
    digest = stable_sha256({"request": request, "response": response})
    existing = session.scalar(
        select(WorktimeRawSnapshot).where(
            WorktimeRawSnapshot.company_id == company_id,
            WorktimeRawSnapshot.period_start == period_start,
            WorktimeRawSnapshot.period_end == period_end,
            WorktimeRawSnapshot.source_type == source_type,
            WorktimeRawSnapshot.source_key == source_key,
            WorktimeRawSnapshot.payload_sha256 == digest,
        )
    )
    if existing:
        return existing, False
    snapshot = WorktimeRawSnapshot(
        company_id=company_id,
        period_start=period_start,
        period_end=period_end,
        source_type=source_type,
        source_key=source_key,
        request_payload=request,
        response_payload=response,
        payload_sha256=digest,
        fetched_at=fetched_at or datetime.now(timezone.utc),
    )
    session.add(snapshot)
    session.flush()
    return snapshot, True


def record_monthly_scope(
    session: Session,
    *,
    company_id: str,
    effective_month: date,
    group_ids: list[str],
    group_names: list[str],
    members_by_group: dict[str, list[str]],
    source_snapshot_ids: list[str] | None = None,
    created_by: str | None = None,
    locked: bool = False,
) -> WorktimeMonthlyScope:
    effective_month = effective_month.replace(day=1)
    members = [
        {
            "group_id": group_id,
            "group_name": group_names[index] if index < len(group_names) else "",
            "employee_ids": sorted(set(members_by_group.get(group_id, []))),
        }
        for index, group_id in enumerate(group_ids)
    ]
    digest = stable_sha256(members)
    latest = session.scalar(
        select(WorktimeMonthlyScope)
        .where(
            WorktimeMonthlyScope.company_id == company_id,
            WorktimeMonthlyScope.effective_month == effective_month,
        )
        .order_by(WorktimeMonthlyScope.scope_version.desc())
    )
    if latest and latest.scope_sha256 == digest:
        if locked and not latest.locked:
            latest.locked = True
        return latest
    version = (latest.scope_version + 1) if latest else 1
    if latest and latest.status == "ACTIVE" and not latest.locked:
        latest.status = "SUPERSEDED"
    scope = WorktimeMonthlyScope(
        company_id=company_id,
        effective_month=effective_month,
        scope_version=version,
        status="ACTIVE",
        group_ids=list(group_ids),
        group_names=list(group_names),
        members=members,
        member_count=len({item for values in members_by_group.values() for item in values}),
        scope_sha256=digest,
        source_snapshot_ids=source_snapshot_ids or [],
        captured_at=datetime.now(timezone.utc),
        locked=locked,
        created_by=created_by,
    )
    session.add(scope)
    session.flush()
    return scope


def get_active_scope(
    session: Session,
    *,
    company_id: str,
    effective_month: date,
) -> WorktimeMonthlyScope | None:
    return session.scalar(
        select(WorktimeMonthlyScope)
        .where(
            WorktimeMonthlyScope.company_id == company_id,
            WorktimeMonthlyScope.effective_month == effective_month.replace(day=1),
            WorktimeMonthlyScope.status == "ACTIVE",
        )
        .order_by(
            WorktimeMonthlyScope.locked.desc(),
            WorktimeMonthlyScope.scope_version.desc(),
        )
    )


def create_rule_set(
    session: Session,
    *,
    company_id: str | None,
    rule_code: str,
    version: str,
    effective_from: date,
    rules: dict[str, Any],
    effective_to: date | None = None,
    description: str = "",
    created_by: str | None = None,
    status: str = "DRAFT",
) -> WorktimeRuleSet:
    rule_set = WorktimeRuleSet(
        company_id=company_id,
        rule_code=rule_code,
        version=version,
        status=status,
        effective_from=effective_from,
        effective_to=effective_to,
        rules=rules,
        description=description,
        created_by=created_by,
        published_at=datetime.now(timezone.utc) if status == "PUBLISHED" else None,
    )
    session.add(rule_set)
    session.flush()
    return rule_set


def ensure_rule_set(
    session: Session,
    *,
    company_id: str,
    rule_code: str,
    version: str,
    effective_from: date,
    rules: dict[str, Any],
    description: str = "",
    created_by: str | None = None,
) -> WorktimeRuleSet:
    existing = session.scalar(
        select(WorktimeRuleSet).where(
            WorktimeRuleSet.company_id == company_id,
            WorktimeRuleSet.rule_code == rule_code,
            WorktimeRuleSet.version == version,
        )
    )
    if existing:
        return existing
    return create_rule_set(
        session,
        company_id=company_id,
        rule_code=rule_code,
        version=version,
        effective_from=effective_from,
        rules=rules,
        description=description,
        created_by=created_by,
        status="PUBLISHED",
    )


def upsert_approval_binding(
    session: Session,
    *,
    company_id: str,
    category: str,
    approval_code: str,
    definition_name: str,
    widget_mapping: dict[str, Any] | None = None,
    status: str = "ACTIVE",
) -> WorktimeApprovalBinding:
    binding = session.scalar(
        select(WorktimeApprovalBinding).where(
            WorktimeApprovalBinding.company_id == company_id,
            WorktimeApprovalBinding.category == category,
            WorktimeApprovalBinding.approval_code == approval_code,
        )
    )
    if not binding:
        binding = WorktimeApprovalBinding(
            company_id=company_id,
            category=category,
            approval_code=approval_code,
            definition_name=definition_name,
            widget_mapping=widget_mapping or {},
            status=status,
        )
        session.add(binding)
    else:
        binding.definition_name = definition_name
        binding.widget_mapping = widget_mapping or binding.widget_mapping
        binding.status = status
    session.flush()
    return binding


def save_calculation_result(
    session: Session,
    *,
    report: WorktimeReport,
    created_by: str | None = None,
    scope_id: str | None = None,
    rule_set_id: str | None = None,
    source_snapshot_ids: list[str] | None = None,
) -> WorktimeCalculationRun:
    run = WorktimeCalculationRun(
        company_id=report.company_id,
        period_start=report.period.start_date,
        period_end=report.period.end_date,
        scope_id=scope_id,
        rule_set_id=rule_set_id,
        status="PARTIAL" if report.warnings else "COMPLETED",
        source_snapshot_ids=source_snapshot_ids or [],
        source_counts=report.source_counts,
        warnings=list(report.warnings),
        created_by=created_by,
        completed_at=datetime.now(timezone.utc),
    )
    session.add(run)
    session.flush()
    summary_map = {
        item["employee_id"]: item for item in report.to_json_dict()["summaries"]
    }
    for person in report.summaries:
        session.add(
            WorktimePersonResult(
                run_id=run.run_id,
                company_id=report.company_id,
                employee_id=person.employee_id,
                name=person.name,
                department=person.department,
                job_title=person.job_title,
                metrics=summary_map[person.employee_id],
                warning_codes=list(person.warning_codes),
            )
        )
    session.flush()
    return run


def save_result_sheets(
    session: Session,
    *,
    run_id: str,
    sheets: list[Any],
    schema_version: str = "v1",
) -> list[WorktimeResultSheet]:
    saved: list[WorktimeResultSheet] = []
    for sheet in sheets:
        columns = list(sheet.columns)
        rows = [list(row) for row in sheet.rows]
        item = WorktimeResultSheet(
            run_id=run_id,
            sheet_key=sheet.key,
            schema_version=schema_version,
            columns=columns,
            rows=rows,
            row_count=len(rows),
            checksum=stable_sha256({"columns": columns, "rows": rows}),
        )
        session.add(item)
        saved.append(item)
    session.flush()
    return saved
