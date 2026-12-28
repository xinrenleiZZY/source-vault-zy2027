from __future__ import annotations

import os
from datetime import date
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from feishu_api.app_registry import FeishuApp
from feishu_api.client import FeishuClient

from ..auth import Principal, get_principal, require_company, require_permission
from ..department_mapping import canonical_department_name
from ..models import AttendanceCompany, EmployeeSnapshot, FeishuConnector
from .attendance_merge import (
    ApprovedLeaveDay,
    apply_approved_leave_days,
    build_approved_leave_daily_row,
    expand_approved_leave_rows,
)
from .export import DAILY_HEADERS, build_summary_workbook
from .export_batch import (
    EXPORT_SHEETS,
    build_export_workbook,
    build_workbook_from_sheets,
)
from .models import PeriodWindow
from .db_models import (
    WorktimeCalculationRun,
    WorktimePersonResult,
    WorktimeResultSheet,
    WorktimeSchedulerRun,
)
from .sheet_data import worktime_sheet_definitions
from .service import WorktimeService
from .source import FeishuWorktimeSource
from ..worktime_scheduler import (
    WorktimeRunAlreadyRunningError,
    begin_manual_worktime_run,
    finish_manual_worktime_run,
    previous_people_map,
    scheduler_catalog,
)

router = APIRouter(prefix="/worktime")
employee_attendance_router = APIRouter()


class WorktimePreviewRequest(BaseModel):
    start_date: date
    end_date: date
    group_ids: list[str] | None = None
    operator_employee_id: str | None = None
    approval_codes: dict[str, list[str]] | None = None
    connector_id: str | None = None
    collect_approvals: bool = True

    @model_validator(mode="after")
    def validate_period(self) -> "WorktimePreviewRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be earlier than start_date")
        if (self.end_date - self.start_date).days + 1 > 31:
            raise ValueError("worktime period must not exceed 31 days")
        return self


class WorktimeBatchExportRequest(BaseModel):
    start_date: date
    end_date: date
    company_ids: list[str] | None = None
    sheet: str = "full"
    run_id: str | None = None

    @field_validator("sheet")
    @classmethod
    def validate_sheet(cls, value: str) -> str:
        if value != "full" and value not in EXPORT_SHEETS:
            raise ValueError("unsupported worktime export sheet")
        return value

    @model_validator(mode="after")
    def validate_period(self) -> "WorktimeBatchExportRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be earlier than start_date")
        if (self.end_date - self.start_date).days + 1 > 31:
            raise ValueError("worktime period must not exceed 31 days")
        return self


def get_session(request: Request):
    session_factory = request.app.state.database.session_factory
    with session_factory() as session:
        yield session


def _connector(
    session: Session,
    company_id: str,
    connector_id: str | None,
) -> FeishuConnector:
    query = select(FeishuConnector).where(
        FeishuConnector.company_id == company_id,
        # ERROR records a failed background sync, not a disabled connector.
        # Worktime is read-only, so a configured connector may still be queried.
        FeishuConnector.status.in_(("ACTIVE", "ERROR")),
    )
    if connector_id:
        query = query.where(FeishuConnector.connector_id == connector_id)
    else:
        query = query.order_by(
            FeishuConnector.is_default.desc(),
            FeishuConnector.created_at,
        )
    connector = session.scalar(query)
    if not connector:
        raise HTTPException(status_code=404, detail="active Feishu connector not found")
    return connector


def _service(
    company: AttendanceCompany,
    connector: FeishuConnector,
    session: Session,
    principal: Principal,
) -> WorktimeService:
    if not os.getenv(connector.secret_env):
        raise HTTPException(
            status_code=503,
            detail=f"connector secret is missing: {connector.secret_env}",
        )
    app = FeishuApp(
        app_key=connector.connector_id,
        name=connector.connector_name,
        app_id=connector.app_id,
        secret_env=connector.secret_env,
        status="ACTIVE",
        capabilities=connector.capabilities or ["attendance"],
    )
    source = FeishuWorktimeSource(FeishuClient(app))
    return WorktimeService(
        source=source,
        company_id=company.company_id,
        company_name=company.company_name,
        timezone_name=company.timezone,
        session=session,
        persist=True,
        created_by=principal.portal_uid,
    )


def _report(
    company_id: str,
    payload: WorktimePreviewRequest,
    session: Session,
    principal: Principal,
    permission: str,
):
    require_permission(principal, permission)
    require_company(principal, company_id)
    company = session.get(AttendanceCompany, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="company not found")
    connector = _connector(session, company_id, payload.connector_id)
    service = _service(company, connector, session, principal)
    previous = previous_people_map(
        session,
        company_id=company_id,
        period_start=payload.start_date,
        period_end=payload.end_date,
    )
    try:
        run_log = begin_manual_worktime_run(
            session,
            company_id=company_id,
            company_name=company.company_name,
            period_start=payload.start_date,
            period_end=payload.end_date,
            operator_uid=principal.portal_uid,
            operator_name=principal.display_name or principal.portal_uid,
        )
    except WorktimeRunAlreadyRunningError as exc:
        raise HTTPException(
            status_code=409,
            detail="当前公司和统计期间已有工时计算正在执行，请稍后刷新页面。",
        ) from exc
    try:
        report = service.preview(
            period=PeriodWindow(payload.start_date, payload.end_date),
            group_ids=payload.group_ids,
            operator_employee_id=payload.operator_employee_id,
            approval_codes=payload.approval_codes,
            collect_approvals=payload.collect_approvals,
        )
        finish_manual_worktime_run(
            session,
            run_id=run_log.id,
            company_name=company.company_name,
            report=report,
            previous=previous,
        )
        return report
    except ValueError as exc:
        finish_manual_worktime_run(
            session,
            run_id=run_log.id,
            company_name=company.company_name,
            error=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        finish_manual_worktime_run(
            session,
            run_id=run_log.id,
            company_name=company.company_name,
            error=str(exc),
        )
        raise HTTPException(status_code=502, detail=f"Feishu read failed: {exc}") from exc


@router.post("/companies/{company_id}/preview")
def preview_worktime(
    company_id: str,
    payload: WorktimePreviewRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    report = _report(
        company_id,
        payload,
        session,
        principal,
        "attendance:worktime:run",
    )
    return report.to_json_dict()


@router.get("/sheet-definitions")
def sheet_definitions(
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    require_permission(principal, "attendance:worktime:view")
    return {"sheets": worktime_sheet_definitions()}


@router.get("/scheduler/runs")
def worktime_scheduler_runs(
    limit: int = Query(default=20, ge=1, le=100),
    company_id: str | None = Query(default=None),
    trigger_type: str | None = Query(default=None, pattern=r"^(MANUAL|SCHEDULED)$"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    require_permission(principal, "attendance:worktime:view")
    query = select(WorktimeSchedulerRun)
    if company_id:
        query = query.where(WorktimeSchedulerRun.company_id == company_id)
    if trigger_type:
        query = query.where(WorktimeSchedulerRun.trigger_type == trigger_type)
    if start_date:
        query = query.where(WorktimeSchedulerRun.period_start == start_date)
    if end_date:
        query = query.where(WorktimeSchedulerRun.period_end == end_date)
    rows = list(
        session.scalars(
            query.order_by(WorktimeSchedulerRun.scheduled_for.desc()).limit(limit)
        ).all()
    )
    return {
        "schedules": scheduler_catalog(),
        "runs": [
            {
                "id": item.id,
                "task_type": item.task_type,
                "trigger_type": item.trigger_type,
                "company_id": item.company_id,
                "schedule_key": item.schedule_key,
                "scheduled_for": item.scheduled_for,
                "period_start": item.period_start,
                "period_end": item.period_end,
                "status": item.status,
                "company_count": item.company_count,
                "previous_people": item.previous_people,
                "current_people": item.current_people,
                "added_people": item.added_people,
                "removed_people": item.removed_people,
                "changed_people": item.changed_people,
                "details": item.details or [],
                "error": item.error,
                "started_at": item.started_at,
                "finished_at": item.finished_at,
                "operator_uid": item.operator_uid,
                "operator_name": item.operator_name,
            }
            for item in rows
        ],
    }


@router.get("/runs/latest")
def latest_worktime_run(
    company_id: str,
    start_date: date,
    end_date: date,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    require_permission(principal, "attendance:worktime:view")
    require_company(principal, company_id)
    run = session.scalar(
        select(WorktimeCalculationRun)
        .join(
            WorktimeResultSheet,
            WorktimeResultSheet.run_id == WorktimeCalculationRun.run_id,
        )
        .where(
            WorktimeCalculationRun.company_id == company_id,
            WorktimeCalculationRun.period_start == start_date,
            WorktimeCalculationRun.period_end == end_date,
            WorktimeCalculationRun.status.in_(("COMPLETED", "PARTIAL")),
        )
        .order_by(WorktimeCalculationRun.created_at.desc())
        .limit(1)
    )
    if not run:
        raise HTTPException(status_code=404, detail="worktime calculation not found")
    sheet_rows = session.scalars(
        select(WorktimeResultSheet)
        .where(WorktimeResultSheet.run_id == run.run_id)
        .order_by(WorktimeResultSheet.id)
    ).all()
    return {
        "run_id": run.run_id,
        "company_id": run.company_id,
        "period": {
            "start_date": run.period_start.isoformat(),
            "end_date": run.period_end.isoformat(),
        },
        "status": run.status,
        "warnings": run.warnings,
        "source_counts": run.source_counts,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "sheets": [
            {
                "key": item.sheet_key,
                "row_count": item.row_count,
                "schema_version": item.schema_version,
            }
            for item in sheet_rows
        ],
    }


@router.get("/runs/{run_id}/sheets/{sheet_key}")
def worktime_run_sheet(
    run_id: str,
    sheet_key: str,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    require_permission(principal, "attendance:worktime:view")
    run = session.get(WorktimeCalculationRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="worktime calculation not found")
    require_company(principal, run.company_id)
    sheet = session.scalar(
        select(WorktimeResultSheet).where(
            WorktimeResultSheet.run_id == run_id,
            WorktimeResultSheet.sheet_key == sheet_key,
        )
    )
    if not sheet:
        raise HTTPException(status_code=404, detail="worktime sheet not found")
    return {
        "run_id": run_id,
        "key": sheet.sheet_key,
        "schema_version": sheet.schema_version,
        "columns": sheet.columns,
        "rows": sheet.rows,
        "row_count": sheet.row_count,
        "checksum": sheet.checksum,
    }


@employee_attendance_router.get("/employee-attendance")
def employee_attendance_table(
    company_id: str,
    start_date: date,
    end_date: date,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    require_permission(principal, "attendance:employee-attendance:read")
    require_company(principal, company_id)
    if end_date < start_date:
        raise HTTPException(
            status_code=400,
            detail="end_date must not be earlier than start_date",
        )
    if (end_date - start_date).days + 1 > 366:
        raise HTTPException(
            status_code=400,
            detail="employee attendance range must not exceed 366 days",
        )
    company = session.get(AttendanceCompany, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="company not found")

    employees = session.scalars(
        select(EmployeeSnapshot)
        .where(EmployeeSnapshot.company_id == company_id)
        .order_by(EmployeeSnapshot.employee_name)
    ).all()
    employee_by_user_id = {
        item.attendance_user_id: item
        for item in employees
        if item.attendance_user_id
    }
    employees_by_name: dict[str, list[EmployeeSnapshot]] = {}
    for item in employees:
        employees_by_name.setdefault(item.employee_name.strip(), []).append(item)

    runs = session.scalars(
        select(WorktimeCalculationRun)
        .where(
            WorktimeCalculationRun.company_id == company_id,
            WorktimeCalculationRun.status.in_(("COMPLETED", "PARTIAL")),
            WorktimeCalculationRun.period_start <= end_date,
            WorktimeCalculationRun.period_end >= start_date,
        )
        .order_by(
            WorktimeCalculationRun.created_at.desc(),
            WorktimeCalculationRun.run_id.desc(),
        )
    ).all()
    if not runs:
        return {
            "company_id": company_id,
            "company_name": company.company_name,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "columns": list(DAILY_HEADERS),
            "rows": [],
            "total": 0,
            "source_runs": [],
        }

    run_ids = [item.run_id for item in runs]
    sheets = session.scalars(
        select(WorktimeResultSheet).where(
            WorktimeResultSheet.run_id.in_(run_ids),
            WorktimeResultSheet.sheet_key.in_(("daily", "leave")),
        )
    ).all()
    daily_sheet_by_run = {
        item.run_id: item for item in sheets if item.sheet_key == "daily"
    }
    leave_sheet_by_run = {
        item.run_id: item for item in sheets if item.sheet_key == "leave"
    }
    person_maps: dict[str, dict[tuple[str, str], EmployeeSnapshot]] = {}
    for result in session.scalars(
        select(WorktimePersonResult).where(
            WorktimePersonResult.run_id.in_(run_ids)
        )
    ).all():
        employee = employee_by_user_id.get(result.employee_id)
        if not employee:
            continue
        bucket = person_maps.setdefault(result.run_id, {})
        name = (result.name or "").strip()
        department = (result.department or "").strip()
        if not name:
            continue
        bucket[(name, department)] = employee
        bucket.setdefault((name, ""), employee)

    def resolve_employee(
        run_id: str,
        raw_name: str,
        raw_department: str,
    ) -> EmployeeSnapshot | None:
        bucket = person_maps.get(run_id, {})
        matched = bucket.get((raw_name, raw_department)) or bucket.get((raw_name, ""))
        if matched:
            return matched
        base_name = raw_name.split("-", 1)[0].strip()
        candidates = (
            employees_by_name.get(raw_name)
            or employees_by_name.get(base_name)
            or []
        )
        if len(candidates) == 1:
            return candidates[0]
        for candidate in candidates:
            if (candidate.department_name or "").strip() == raw_department:
                return candidate
        return None

    stored_columns: list[str] | None = None
    rows: list[dict[str, Any]] = []
    rows_by_key: dict[str, dict[str, Any]] = {}
    display_name_by_identity: dict[str, str] = {}
    seen: set[str] = set()
    source_runs: list[str] = []
    for run in runs:
        sheet = daily_sheet_by_run.get(run.run_id)
        if not sheet:
            continue
        if stored_columns is None and sheet.columns:
            stored_columns = list(sheet.columns)
        column_count = len(sheet.columns) if sheet.columns else len(DAILY_HEADERS)
        added = False
        for raw in sheet.rows or []:
            if not isinstance(raw, list) or len(raw) < 3:
                continue
            raw_date = str(raw[2] or "").strip()
            try:
                work_date = date.fromisoformat(raw_date)
            except ValueError:
                continue
            if work_date < start_date or work_date > end_date:
                continue
            raw_name = str(raw[0] or "").strip()
            source_department = str(raw[1] or "").strip()
            raw_department = canonical_department_name(source_department)
            employee = resolve_employee(run.run_id, raw_name, raw_department)
            if not employee and raw_department != source_department:
                employee = resolve_employee(
                    run.run_id,
                    raw_name,
                    source_department,
                )
            identity = (
                employee.attendance_employee_id
                if employee
                else f"{raw_name}|{raw_department}"
            )
            key = f"{identity}|{raw_date}"
            if key in seen:
                continue
            seen.add(key)
            display_name_by_identity.setdefault(identity, raw_name)
            values = list(raw[:column_count])
            if len(values) < column_count:
                values.extend([None] * (column_count - len(values)))
            if len(values) > 1:
                values[1] = raw_department
            row_payload = {
                "company_id": company_id,
                "company_name": company.company_name,
                "employee_no": (employee.employee_no or "") if employee else "",
                "values": values,
            }
            rows.append(row_payload)
            rows_by_key[key] = row_payload
            added = True
        if added:
            source_runs.append(run.run_id)

    leave_run_id = next(
        (run.run_id for run in runs if run.run_id in leave_sheet_by_run),
        None,
    )
    leave_sheet = (
        leave_sheet_by_run.get(leave_run_id) if leave_run_id else None
    )
    leave_days_by_key: dict[
        str,
        tuple[ApprovedLeaveDay, list[ApprovedLeaveDay], EmployeeSnapshot | None],
    ] = {}
    if leave_sheet:
        for fact in expand_approved_leave_rows(leave_sheet.rows or []):
            if fact.work_date < start_date or fact.work_date > end_date:
                continue
            employee = employee_by_user_id.get(fact.employee_user_id)
            if not employee:
                fact_department = canonical_department_name(fact.department)
                employee = resolve_employee(
                    leave_run_id or "",
                    fact.name,
                    fact_department,
                )
            identity = (
                employee.attendance_employee_id
                if employee
                else fact.employee_user_id or fact.name
            )
            if not identity:
                continue
            key = f"{identity}|{fact.work_date.isoformat()}"
            existing = leave_days_by_key.get(key)
            if existing:
                existing[1].append(fact)
            else:
                leave_days_by_key[key] = (fact, [fact], employee)

        leave_added = False
        result_column_count = len(stored_columns or DAILY_HEADERS)
        for key, (first, facts, employee) in leave_days_by_key.items():
            row_payload = rows_by_key.get(key)
            if row_payload is not None:
                changed = apply_approved_leave_days(
                    row_payload["values"],
                    facts,
                )
                leave_added = leave_added or changed
                continue

            identity = (
                employee.attendance_employee_id
                if employee
                else first.employee_user_id or first.name
            )
            display_name = (
                display_name_by_identity.get(identity)
                or (employee.employee_name if employee else "")
                or first.name
            )
            department = canonical_department_name(
                (employee.department_name if employee else "") or first.department
            )
            values = build_approved_leave_daily_row(
                column_count=result_column_count,
                display_name=display_name,
                department=department,
                leave_days=facts,
            )
            row_payload = {
                "company_id": company_id,
                "company_name": company.company_name,
                "employee_no": (employee.employee_no or "") if employee else "",
                "values": values,
            }
            rows.append(row_payload)
            rows_by_key[key] = row_payload
            seen.add(key)
            leave_added = True
        if leave_added and leave_run_id and leave_run_id not in source_runs:
            source_runs.append(leave_run_id)

    def row_sort_key(item: dict[str, Any]) -> tuple[str, int, str, str]:
        values = item["values"]
        raw_name = str(values[0] if len(values) > 0 else "")
        raw_date = str(values[2] if len(values) > 2 else "")
        try:
            date_order = -date.fromisoformat(raw_date).toordinal()
        except ValueError:
            date_order = 0
        department = str(values[1] if len(values) > 1 else "")
        return raw_name, date_order, department, str(item["company_name"])

    rows.sort(key=row_sort_key)
    return {
        "company_id": company_id,
        "company_name": company.company_name,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "columns": stored_columns or list(DAILY_HEADERS),
        "rows": rows,
        "total": len(rows),
        "source_runs": source_runs,
    }


@router.post("/companies/{company_id}/export")
def export_worktime(
    company_id: str,
    payload: WorktimePreviewRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> Response:
    report = _report(
        company_id,
        payload,
        session,
        principal,
        "attendance:worktime:export",
    )
    content = build_summary_workbook([report])
    filename = (
        f"{report.company_name}_{report.period.start_date:%Y.%m.%d}-"
        f"{report.period.end_date:%m.%d}_工时汇总.xlsx"
    )
    return Response(
        content=content,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )


@router.post("/export")
def export_worktime_batch(
    payload: WorktimeBatchExportRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> Response:
    require_permission(principal, "attendance:worktime:export")
    query = select(AttendanceCompany).where(AttendanceCompany.status == "ACTIVE")
    if payload.company_ids:
        query = query.where(AttendanceCompany.company_id.in_(payload.company_ids))
    companies = list(session.scalars(query.order_by(AttendanceCompany.company_name)).all())
    companies = [item for item in companies if principal.can_access_company(item.company_id)]
    if not companies:
        raise HTTPException(status_code=404, detail="no accessible company found")
    if payload.run_id and len(companies) != 1:
        raise HTTPException(
            status_code=400,
            detail="run_id only supports a single-company export",
        )
    if payload.run_id:
        run = session.get(WorktimeCalculationRun, payload.run_id)
        if (
            not run
            or run.company_id != companies[0].company_id
            or run.period_start != payload.start_date
            or run.period_end != payload.end_date
        ):
            raise HTTPException(status_code=404, detail="worktime calculation not found")
        stored = session.scalars(
            select(WorktimeResultSheet).where(
                WorktimeResultSheet.run_id == run.run_id
            )
        ).all()
        sheet_map = {
            item.sheet_key: {
                "columns": item.columns,
                "rows": item.rows,
            }
            for item in stored
        }
        try:
            content = build_workbook_from_sheets(
                companies[0].company_name,
                payload.start_date,
                sheet_map,
                payload.sheet,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        suffix = (
            "工时汇总"
            if payload.sheet == "full"
            else EXPORT_SHEETS[payload.sheet]
        )
        filename = (
            f"{companies[0].company_name}_{payload.start_date:%Y.%m.%d}-"
            f"{payload.end_date:%m.%d}_{suffix}.xlsx"
        )
        return Response(
            content=content,
            media_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
            },
        )
    reports = []
    for company in companies:
        single_payload = WorktimePreviewRequest(
            start_date=payload.start_date,
            end_date=payload.end_date,
            collect_approvals=True,
        )
        reports.append(
            _report(
                company.company_id,
                single_payload,
                session,
                principal,
                "attendance:worktime:export",
            )
        )
    try:
        content = build_export_workbook(reports, payload.sheet)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    scope_name = "多公司合并" if len(reports) > 1 else reports[0].company_name
    suffix = (
        "工时汇总"
        if payload.sheet == "full"
        else EXPORT_SHEETS[payload.sheet]
    )
    filename = (
        f"{scope_name}_{payload.start_date:%Y.%m.%d}-"
        f"{payload.end_date:%m.%d}_{suffix}.xlsx"
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
