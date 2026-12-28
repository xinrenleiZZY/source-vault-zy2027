from __future__ import annotations

import os
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from typing import Annotated, Any, Literal
from urllib.parse import quote
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from openpyxl import Workbook
from fastapi.responses import Response as FileResponse
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .auth import (
    Principal,
    get_employee_detail_principal,
    get_principal,
    require_company,
    require_permission,
)
from .department_mapping import canonical_department_name
from .connector_secrets import inject_connector_secret
from .connector_sync_jobs import (
    SyncAlreadyRunningError,
    claim_sync_job,
    finish_sync_job,
    latest_sync_job,
    sync_job_dict,
)
from .approver_sync import ScheduleApproverSyncService
from .feishu_export import build_feishu_general_workbook
from .feishu_sync import FeishuSyncService
from .feishu_write_errors import explain_schedule_write_error
from .holidays import HOLIDAY_SOURCES, holiday_items
from .models import (
    AttendanceCompany,
    AttendanceGroupSnapshot,
    AttendanceGroupShiftSnapshot,
    AuditEvent,
    CompanyCalendarDate,
    DailySchedule,
    EmployeeSnapshot,
    FeishuConnector,
    ManualScheduleOverride,
    RuleBinding,
    ScheduleApprover,
    ScheduleGenerationRun,
    ScheduleRule,
    ScheduleSubmission,
    ScheduleTask,
    ScheduleTaskItem,
    ShiftSnapshot,
    utc_now,
)
from .planner import month_days, plan_day
from .schedule_task_runner import month_sequence, run_schedule_task
from .schemas import (
    AttendanceGroupBatch,
    BindingCreate,
    BindingUpdate,
    CalendarDateBatch,
    CalendarDateUpsert,
    CalendarSyncRequest,
    CompanyCreate,
    ConnectorCreate,
    ConnectorUpdate,
    DailyScheduleRead,
    EmployeeAssignmentUpdate,
    EmployeeBatch,
    EmployeeProfileUpdate,
    HolidayUpdateRequest,
    ManualOverrideCreate,
    RuleCreate,
    RuleDefinition,
    RuleRead,
    RuleUpdate,
    ScheduleExportRequest,
    ScheduleGenerateRequest,
    ScheduleSubmitRequest,
    ScheduleSubmissionRequest,
    ScheduleTaskCreate,
    ShiftBatch,
)


router = APIRouter(prefix="/api/hr-attendance")
SHANGHAI_TIMEZONE = ZoneInfo("Asia/Shanghai")


def get_session(request: Request):
    session_factory = request.app.state.database.session_factory
    with session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]
EmployeeDetailPrincipalDep = Annotated[
    Principal,
    Depends(get_employee_detail_principal),
]


def _company(session: Session, company_id: str) -> AttendanceCompany:
    company = session.get(AttendanceCompany, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="company not found")
    return company


def _audit(
    session: Session,
    principal: Principal,
    *,
    company_id: str,
    action: str,
    object_type: str,
    object_id: str,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditEvent(
            audit_id=str(uuid4()),
            company_id=company_id,
            portal_tenant_id=principal.portal_tenant_id,
            portal_uid=principal.portal_uid,
            operator_name=principal.display_name,
            action=action,
            event_kind="BUSINESS",
            object_type=object_type,
            object_id=object_id,
            detail=detail or {},
            request_id=principal.request_id,
        )
    )


def _connector_dict(item: FeishuConnector) -> dict:
    return {
        "company_id": item.company_id,
        "connector_id": item.connector_id,
        "connector_name": item.connector_name,
        "app_id": item.app_id,
        "secret_env": item.secret_env,
        "secret_available": bool(os.getenv(item.secret_env)),
        "capabilities": item.capabilities,
        "status": item.status,
        "is_default": item.is_default,
        "last_sync_at": item.last_sync_at,
        "last_error": item.last_error,
        "created_at": item.created_at,
    }


GENDER_LABELS = {
    "male": "男",
    "female": "女",
    "unknown": "未知",
}


def _employee_dict(item: EmployeeSnapshot) -> dict[str, Any]:
    gender = (item.gender or "").strip().lower()
    return {
        "attendance_employee_id": item.attendance_employee_id,
        "employee_name": item.employee_name,
        "department_id": item.department_id,
        "department_name": item.department_name,
        "employee_no": item.employee_no,
        "job_title": item.job_title or "",
        "gender": gender,
        "gender_label": GENDER_LABELS.get(gender, ""),
        "open_id": item.open_id or "",
        "union_id": item.union_id or "",
        "open_id_app_id": item.open_id_app_id or "",
        "identity_synced_at": item.identity_synced_at.isoformat()
        if item.identity_synced_at
        else None,
        "attendance_user_id": item.attendance_user_id,
        "attendance_group_id": item.attendance_group_id,
        "in_attendance": item.in_attendance,
        "shift_id": item.shift_id,
        "personnel_group_code": item.personnel_group_code,
        "status": item.status,
        "effective_from": item.effective_from.isoformat()
        if item.effective_from
        else None,
        "effective_to": item.effective_to.isoformat()
        if item.effective_to
        else None,
        "source_updated_at": item.source_updated_at.isoformat()
        if item.source_updated_at
        else None,
    }


def _approver_dict(item: ScheduleApprover) -> dict:
    return {
        "user_id": item.user_id,
        "user_name": item.user_name,
        "group_ids": item.group_ids or [],
        "group_names": item.group_names or [],
        "source_connector_id": item.source_connector_id,
        "status": item.status,
        "is_selected": item.is_selected,
        "synced_at": item.synced_at,
        "updated_at": item.updated_at,
    }


def _binding_dict(item: RuleBinding) -> dict:
    return {
        "binding_id": item.binding_id,
        "company_id": item.company_id,
        "attendance_group_id": item.attendance_group_id,
        "personnel_group_code": item.personnel_group_code,
        "shift_id": item.shift_id,
        "rule_id": item.rule_id,
        "effective_from": item.effective_from,
        "effective_to": item.effective_to,
        "priority": item.priority,
        "status": item.status,
        "note": item.note or "",
        "created_by": item.created_by or "",
        "updated_by": item.updated_by or "",
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _change_log(
    session: Session,
    *,
    object_type: str,
    object_id: str,
) -> list[dict]:
    events = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.object_type == object_type,
            AuditEvent.object_id == object_id,
            AuditEvent.event_kind == "BUSINESS",
        )
        .order_by(AuditEvent.created_at.desc())
    ).all()
    return [
        {
            "action": item.action,
            "operator_uid": item.portal_uid,
            "operator_name": item.operator_name or item.portal_uid,
            "created_at": item.created_at,
            "detail": item.detail or {},
        }
        for item in events
    ]


@router.get("/health")
def health(request: Request) -> dict:
    database_up = True
    try:
        with request.app.state.database.engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    except Exception:
        database_up = False
    return {
        "status": "ok" if database_up else "degraded",
        "module": request.app.state.settings.service_name,
        "version": request.app.state.settings.service_version,
        "database": "up" if database_up else "down",
        "scheduler_enabled": request.app.state.settings.scheduler_enabled,
        "connector_sync_enabled": (
            request.app.state.settings.connector_sync_enabled
        ),
        "connector_sync_interval_hours": (
            request.app.state.settings.connector_sync_interval_hours
        ),
        "feishu_write_enabled": request.app.state.settings.feishu_write_enabled,
        "feishu_schedule_write_enabled": (
            request.app.state.settings.feishu_schedule_write_enabled
        ),
    }


@router.get("/meta")
def meta(request: Request) -> dict:
    return {
        "id": "hr-attendance",
        "name": "人事考勤",
        "department": "人事部",
        "version": request.app.state.settings.service_version,
        "api_version": "v1",
        "health": "/api/hr-attendance/health",
        "ui": {"mode": "platform"},
    }


@router.get("/audit-events")
def list_audit_events(
    session: SessionDep,
    principal: PrincipalDep,
    company_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    operator: str | None = Query(default=None),
    q: str | None = Query(default=None),
    since: str | None = Query(default=None),
    until: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict]:
    require_permission(principal, "attendance:audit:read")
    statement = select(AuditEvent)
    if company_id:
        require_company(principal, company_id)
        related_request_ids = select(AuditEvent.request_id).where(
            AuditEvent.company_id == company_id,
            AuditEvent.event_kind == "BUSINESS",
            AuditEvent.request_id.is_not(None),
        )
        statement = statement.where(
            or_(
                AuditEvent.company_id == company_id,
                and_(
                    AuditEvent.company_id == "GLOBAL",
                    AuditEvent.event_kind == "REQUEST",
                    AuditEvent.request_id.in_(related_request_ids),
                ),
            )
        )
    elif "*" not in principal.allowed_company_ids:
        allowed = set(principal.allowed_company_ids) | {"GLOBAL"}
        statement = statement.where(AuditEvent.company_id.in_(allowed))
    if action:
        statement = statement.where(AuditEvent.action == action)
    if operator:
        keyword = f"%{operator.strip()}%"
        statement = statement.where(
            or_(
                AuditEvent.operator_name.ilike(keyword),
                AuditEvent.portal_uid.ilike(keyword),
            )
        )
    if q:
        keyword = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                AuditEvent.action.ilike(keyword),
                AuditEvent.operator_name.ilike(keyword),
                AuditEvent.portal_uid.ilike(keyword),
                AuditEvent.object_id.ilike(keyword),
                AuditEvent.request_path.ilike(keyword),
                AuditEvent.ip_address.ilike(keyword),
            )
        )
    if since:
        try:
            since_value = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid since") from exc
        if since_value.tzinfo is None:
            since_value = since_value.replace(tzinfo=timezone.utc)
        statement = statement.where(AuditEvent.created_at >= since_value)
    if until:
        try:
            until_value = datetime.fromisoformat(until.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid until") from exc
        if until_value.tzinfo is None:
            until_value = until_value.replace(tzinfo=timezone.utc)
        statement = statement.where(AuditEvent.created_at <= until_value)
    rows = session.scalars(
        statement.order_by(AuditEvent.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        {
            "audit_id": item.audit_id,
            "company_id": item.company_id,
            "portal_tenant_id": item.portal_tenant_id,
            "portal_uid": item.portal_uid,
            "operator_name": item.operator_name or item.portal_uid,
            "action": item.action,
            "event_kind": item.event_kind,
            "object_type": item.object_type,
            "object_id": item.object_id,
            "http_method": item.http_method,
            "request_path": item.request_path,
            "status_code": item.status_code,
            "ip_address": item.ip_address,
            "duration_ms": item.duration_ms,
            "detail": item.detail or {},
            "request_id": item.request_id,
            "created_at": item.created_at,
        }
        for item in rows
    ]


@router.get("/companies")
def list_companies(
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:company:read")
    statement = select(AttendanceCompany).order_by(AttendanceCompany.company_code)
    if "*" not in principal.allowed_company_ids:
        if not principal.allowed_company_ids:
            return []
        statement = statement.where(
            AttendanceCompany.company_id.in_(principal.allowed_company_ids)
        )
    companies = session.scalars(statement).all()
    return [
        {
            "company_id": item.company_id,
            "company_code": item.company_code,
            "company_name": item.company_name,
            "feishu_tenant_key": item.feishu_tenant_key,
            "timezone": item.timezone,
            "status": item.status,
            "created_at": item.created_at,
        }
        for item in companies
    ]


@router.post("/companies", status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:company:manage")
    require_company(principal, payload.company_id)
    if session.get(AttendanceCompany, payload.company_id):
        raise HTTPException(status_code=409, detail="company already exists")
    company = AttendanceCompany(
        company_id=payload.company_id,
        company_code=payload.company_code,
        company_name=payload.company_name,
        feishu_tenant_key=payload.feishu_tenant_key,
        timezone=payload.timezone,
    )
    session.add(company)
    _audit(
        session,
        principal,
        company_id=company.company_id,
        action="company.create",
        object_type="attendance_company",
        object_id=company.company_id,
    )
    session.commit()
    return {
        "company_id": company.company_id,
        "company_code": company.company_code,
        "company_name": company.company_name,
        "feishu_tenant_key": company.feishu_tenant_key,
        "timezone": company.timezone,
        "status": company.status,
        "created_at": company.created_at,
    }


@router.get("/companies/{company_id}/connectors")
def list_connectors(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:connector:read")
    require_company(principal, company_id)
    _company(session, company_id)
    items = session.scalars(
        select(FeishuConnector)
        .where(FeishuConnector.company_id == company_id)
        .order_by(
            FeishuConnector.is_default.desc(),
            FeishuConnector.connector_name,
        )
    ).all()
    return [_connector_dict(item) for item in items]


@router.post(
    "/companies/{company_id}/connectors",
    status_code=status.HTTP_201_CREATED,
)
def create_connector(
    company_id: str,
    payload: ConnectorCreate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:manage")
    require_company(principal, company_id)
    _company(session, company_id)
    if session.get(FeishuConnector, payload.connector_id):
        raise HTTPException(status_code=409, detail="connector already exists")
    existing_count = len(
        session.scalars(
            select(FeishuConnector).where(
                FeishuConnector.company_id == company_id
            )
        ).all()
    )
    make_default = payload.is_default or existing_count == 0
    if make_default:
        for item in session.scalars(
            select(FeishuConnector).where(
                FeishuConnector.company_id == company_id
            )
        ).all():
            item.is_default = False
        session.flush()
    connector = FeishuConnector(
        connector_id=payload.connector_id,
        company_id=company_id,
        connector_name=payload.connector_name,
        app_id=payload.app_id,
        secret_env=payload.secret_env,
        capabilities=payload.capabilities,
        is_default=make_default,
    )
    session.add(connector)
    _audit(
        session,
        principal,
        company_id=company_id,
        action="connector.create",
        object_type="feishu_connector",
        object_id=connector.connector_id,
        detail={"app_id": connector.app_id},
    )
    session.commit()
    return _connector_dict(connector)


@router.patch("/companies/{company_id}/connectors/{connector_id}")
def update_connector(
    company_id: str,
    connector_id: str,
    payload: ConnectorUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:manage")
    require_company(principal, company_id)
    connector = session.get(FeishuConnector, connector_id)
    if not connector or connector.company_id != company_id:
        raise HTTPException(status_code=404, detail="connector not found")
    values = payload.model_dump(exclude_none=True)
    secret = values.pop("secret", None)
    if "app_id" in values:
        duplicate = session.scalar(
            select(FeishuConnector).where(
                FeishuConnector.company_id == company_id,
                FeishuConnector.app_id == values["app_id"],
                FeishuConnector.connector_id != connector_id,
            )
        )
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="this app_id is already registered for the company",
            )
    if secret:
        try:
            inject_connector_secret(
                str(values.get("secret_env") or connector.secret_env),
                str(secret),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    make_default = values.pop("is_default", None)
    for key, value in values.items():
        setattr(connector, key, value)
    if make_default:
        if connector.status == "DISABLED":
            raise HTTPException(
                status_code=409,
                detail="disabled connectors cannot be selected as default",
            )
        for item in session.scalars(
            select(FeishuConnector).where(
                FeishuConnector.company_id == company_id,
                FeishuConnector.connector_id != connector_id,
            )
        ).all():
            item.is_default = False
        session.flush()
        connector.is_default = True
    _audit(
        session,
        principal,
        company_id=company_id,
        action="connector.update",
        object_type="feishu_connector",
        object_id=connector_id,
        detail={"fields": list(values), "is_default": connector.is_default},
    )
    session.commit()
    return _connector_dict(connector)


@router.delete("/companies/{company_id}/connectors/{connector_id}")
def delete_connector(
    company_id: str,
    connector_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:manage")
    require_company(principal, company_id)
    connector = session.get(FeishuConnector, connector_id)
    if not connector or connector.company_id != company_id:
        raise HTTPException(status_code=404, detail="connector not found")
    if connector.is_default:
        raise HTTPException(
            status_code=409,
            detail="the selected default connector cannot be deleted",
        )
    was_default = connector.is_default
    session.delete(connector)
    session.flush()
    replacement = None
    if was_default:
        replacement = session.scalar(
            select(FeishuConnector)
            .where(
                FeishuConnector.company_id == company_id,
                FeishuConnector.status == "ACTIVE",
            )
            .order_by(FeishuConnector.created_at)
        )
        if replacement:
            replacement.is_default = True
    _audit(
        session,
        principal,
        company_id=company_id,
        action="connector.delete",
        object_type="feishu_connector",
        object_id=connector_id,
        detail={
            "was_default": was_default,
            "replacement_default": replacement.connector_id
            if replacement
            else None,
        },
    )
    session.commit()
    return {
        "deleted": True,
        "connector_id": connector_id,
        "default_connector_id": replacement.connector_id
        if replacement
        else None,
    }


@router.get("/companies/{company_id}/schedule-approvers")
def list_schedule_approvers(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:settings:manage")
    require_company(principal, company_id)
    rows = session.scalars(
        select(ScheduleApprover)
        .where(ScheduleApprover.company_id == company_id)
        .order_by(
            ScheduleApprover.is_selected.desc(),
            ScheduleApprover.status,
            ScheduleApprover.user_name,
        )
    ).all()
    return [_approver_dict(item) for item in rows]


@router.post("/companies/{company_id}/schedule-approvers/sync")
def sync_schedule_approvers(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:settings:manage")
    require_company(principal, company_id)
    _company(session, company_id)
    connector = session.scalar(
        select(FeishuConnector).where(
            FeishuConnector.company_id == company_id,
            FeishuConnector.status == "ACTIVE",
        )
        .order_by(
            FeishuConnector.is_default.desc(),
            FeishuConnector.created_at,
        )
    )
    if not connector:
        raise HTTPException(
            status_code=409,
            detail="no active Feishu connector is configured",
        )
    try:
        result = ScheduleApproverSyncService(session, connector).sync()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    _audit(
        session,
        principal,
        company_id=company_id,
        action="schedule.approver.sync",
        object_type="schedule_approver",
        object_id=company_id,
        detail={
            "connector_id": connector.connector_id,
            "approver_count": result["approver_count"],
        },
    )
    session.commit()
    return result


@router.post(
    "/companies/{company_id}/schedule-approvers/{user_id}/select"
)
def select_schedule_approver(
    company_id: str,
    user_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:settings:manage")
    require_company(principal, company_id)
    target = session.scalar(
        select(ScheduleApprover).where(
            ScheduleApprover.company_id == company_id,
            ScheduleApprover.user_id == user_id,
        )
    )
    if not target:
        raise HTTPException(status_code=404, detail="approver option not found")
    if target.status != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail="only active approver options can be selected",
        )
    for item in session.scalars(
        select(ScheduleApprover).where(
            ScheduleApprover.company_id == company_id,
            ScheduleApprover.is_selected.is_(True),
        )
    ).all():
        item.is_selected = False
    session.flush()
    target.is_selected = True
    _audit(
        session,
        principal,
        company_id=company_id,
        action="schedule.approver.select",
        object_type="schedule_approver",
        object_id=user_id,
        detail={
            "user_name": target.user_name,
            "group_names": target.group_names,
        },
    )
    session.commit()
    return _approver_dict(target)


@router.post("/companies/{company_id}/connectors/{connector_id}/sync")
def sync_connector(
    company_id: str,
    connector_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:sync")
    require_company(principal, company_id)
    connector = session.get(FeishuConnector, connector_id)
    if not connector or connector.company_id != company_id:
        raise HTTPException(status_code=404, detail="connector not found")
    if connector.status == "DISABLED":
        raise HTTPException(status_code=409, detail="connector is disabled")
    try:
        job = claim_sync_job(
            session,
            company_id=company_id,
            connector_id=connector_id,
            created_by=principal.portal_uid,
        )
    except SyncAlreadyRunningError as exc:
        raise HTTPException(
            status_code=409,
            detail="当前公司已有飞书同步任务正在执行，请稍后刷新状态。",
        ) from exc
    try:
        result = FeishuSyncService(session, connector).sync()
    except ValueError as exc:
        finish_sync_job(
            session,
            job.job_id,
            status="FAILED",
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        finish_sync_job(
            session,
            job.job_id,
            status="FAILED",
            error=str(exc),
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    summary = {
        "groups": result.groups,
        "employees": result.employees,
        "shifts": result.shifts,
        "deactivated_employees": result.deactivated_employees,
        "out_of_attendance_employees": result.out_of_attendance_employees,
        "inferred_shift_employees": result.inferred_shift_employees,
        "inferred_personnel_groups": result.inferred_personnel_groups,
        "warnings": result.warnings,
    }
    finish_sync_job(
        session,
        job.job_id,
        status="SUCCESS",
        summary=summary,
    )
    _audit(
        session,
        principal,
        company_id=company_id,
        action="connector.sync",
        object_type="feishu_connector",
        object_id=connector_id,
        detail={
            "groups": result.groups,
            "employees": result.employees,
            "shifts": result.shifts,
            "deactivated_employees": result.deactivated_employees,
            "out_of_attendance_employees": (
                result.out_of_attendance_employees
            ),
            "tenant_key": result.tenant_key,
            "inferred_shift_employees": result.inferred_shift_employees,
            "inferred_personnel_groups": result.inferred_personnel_groups,
        },
    )
    session.commit()
    return {
        "connector_id": connector_id,
        "groups": result.groups,
        "employees": result.employees,
        "shifts": result.shifts,
        "deactivated_employees": result.deactivated_employees,
        "out_of_attendance_employees": result.out_of_attendance_employees,
        "tenant_key": result.tenant_key,
        "inferred_shift_employees": result.inferred_shift_employees,
        "inferred_personnel_groups": result.inferred_personnel_groups,
        "warnings": result.warnings,
    }


@router.get("/companies/{company_id}/connector-sync/status")
def connector_sync_status(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:read")
    require_company(principal, company_id)
    _company(session, company_id)
    job = latest_sync_job(session, company_id)
    return {
        "company_id": company_id,
        **sync_job_dict(job),
    }


@router.post("/companies/{company_id}/attendance-groups")
def upsert_attendance_groups(
    company_id: str,
    payload: AttendanceGroupBatch,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:sync")
    require_company(principal, company_id)
    _company(session, company_id)
    existing = {
        item.attendance_group_id: item
        for item in session.scalars(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == company_id
            )
        ).all()
    }
    for item in payload.items:
        row = existing.get(item.attendance_group_id)
        if row:
            row.group_name = item.group_name
            row.source_updated_at = utc_now()
        else:
            session.add(
                AttendanceGroupSnapshot(
                    company_id=company_id,
                    attendance_group_id=item.attendance_group_id,
                    group_name=item.group_name,
                )
            )
    session.commit()
    return {"upserted": len(payload.items)}


@router.get("/companies/{company_id}/attendance-groups")
def list_attendance_groups(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:group:read")
    require_company(principal, company_id)
    rows = session.scalars(
        select(AttendanceGroupSnapshot)
        .where(AttendanceGroupSnapshot.company_id == company_id)
        .order_by(AttendanceGroupSnapshot.group_name)
    ).all()
    return [
        {
            "attendance_group_id": item.attendance_group_id,
            "group_name": item.group_name,
            "source_updated_at": item.source_updated_at,
        }
        for item in rows
    ]


@router.post("/companies/{company_id}/shifts")
def upsert_shifts(
    company_id: str,
    payload: ShiftBatch,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:sync")
    require_company(principal, company_id)
    _company(session, company_id)
    existing = {
        item.shift_id: item
        for item in session.scalars(
            select(ShiftSnapshot).where(ShiftSnapshot.company_id == company_id)
        ).all()
    }
    for item in payload.items:
        row = existing.get(item.shift_id)
        if row:
            row.shift_name = item.shift_name
            row.rules = item.rules
            row.source_updated_at = utc_now()
        else:
            session.add(
                ShiftSnapshot(
                    company_id=company_id,
                    shift_id=item.shift_id,
                    shift_name=item.shift_name,
                    rules=item.rules,
                )
            )
    session.commit()
    return {"upserted": len(payload.items)}


@router.post("/companies/{company_id}/employees")
def upsert_employees(
    company_id: str,
    payload: EmployeeBatch,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:connector:sync")
    require_company(principal, company_id)
    _company(session, company_id)
    existing = {
        item.attendance_employee_id: item
        for item in session.scalars(
            select(EmployeeSnapshot).where(
                EmployeeSnapshot.company_id == company_id
            )
        ).all()
    }
    for item in payload.items:
        row = existing.get(item.attendance_employee_id)
        values = item.model_dump(exclude_unset=True)
        if values.get("department_name"):
            values["department_name"] = canonical_department_name(
                values["department_name"]
            )
        if row:
            for key, value in values.items():
                setattr(row, key, value)
            row.source_updated_at = utc_now()
        else:
            session.add(
                EmployeeSnapshot(
                    company_id=company_id,
                    **values,
                )
            )
    session.commit()
    return {"upserted": len(payload.items)}


@router.get("/companies/{company_id}/employees")
def list_employees(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
    in_attendance_only: bool = Query(default=False),
    query_text: str | None = Query(default=None, alias="query", max_length=100),
    department_name: str | None = Query(default=None, max_length=200),
    status_filter: Literal["ACTIVE", "INACTIVE"] | None = Query(
        default=None,
        alias="status",
    ),
) -> list[dict]:
    require_permission(principal, "attendance:employee:read")
    require_company(principal, company_id)
    statement = (
        select(EmployeeSnapshot)
        .where(EmployeeSnapshot.company_id == company_id)
        .order_by(
            EmployeeSnapshot.in_attendance.desc(),
            EmployeeSnapshot.employee_name,
        )
    )
    if in_attendance_only:
        statement = statement.where(EmployeeSnapshot.in_attendance.is_(True))
    if department_name:
        statement = statement.where(
            EmployeeSnapshot.department_name
            == canonical_department_name(department_name)
        )
    if status_filter:
        statement = statement.where(EmployeeSnapshot.status == status_filter)
    rows = session.scalars(statement).all()
    if query_text:
        needle = query_text.strip().lower()
        rows = [
            item
            for item in rows
            if needle
            in " ".join(
                [
                    item.employee_name or "",
                    item.employee_no or "",
                    item.department_name or "",
                    item.job_title or "",
                    item.attendance_employee_id or "",
                    item.attendance_user_id or "",
                    item.open_id or "",
                    item.union_id or "",
                ]
            ).lower()
        ]
    return [_employee_dict(item) for item in rows]


@router.get("/companies/{company_id}/employees/{employee_id}")
def employee_detail(
    company_id: str,
    employee_id: str,
    session: SessionDep,
    principal: EmployeeDetailPrincipalDep,
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
) -> dict:
    require_permission(principal, "attendance:employee:read")
    require_company(principal, company_id)
    employee = session.scalar(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.attendance_employee_id == employee_id,
        )
    )
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    group = (
        session.scalar(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == company_id,
                AttendanceGroupSnapshot.attendance_group_id
                == employee.attendance_group_id,
            )
        )
        if employee.attendance_group_id
        else None
    )
    shift = (
        session.scalar(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == company_id,
                ShiftSnapshot.shift_id == employee.shift_id,
            )
        )
        if employee.shift_id
        else None
    )
    today = date.today()
    binding = session.scalar(
        select(RuleBinding)
        .where(
            RuleBinding.company_id == company_id,
            RuleBinding.status == "ACTIVE",
            RuleBinding.attendance_group_id == employee.attendance_group_id,
            RuleBinding.personnel_group_code == employee.personnel_group_code,
            RuleBinding.shift_id == employee.shift_id,
            RuleBinding.effective_from <= today,
            or_(RuleBinding.effective_to.is_(None), RuleBinding.effective_to >= today),
        )
        .order_by(RuleBinding.priority.desc())
        .limit(1)
    )
    rule = session.get(ScheduleRule, binding.rule_id) if binding else None

    from .worktime.db_models import (
        WorktimeCalculationRun,
        WorktimePersonResult,
        WorktimeResultSheet,
    )

    if start_date and end_date:
        if end_date < start_date:
            raise HTTPException(
                status_code=400,
                detail="end_date must not be earlier than start_date",
            )
        range_start, range_end = start_date, end_date
    else:
        selected_month = month or today.strftime("%Y-%m")
        year, month_number = (int(part) for part in selected_month.split("-"))
        range_start = date(year, month_number, 1)
        next_month = (
            date(year + 1, 1, 1)
            if month_number == 12
            else date(year, month_number + 1, 1)
        )
        range_end = date.fromordinal(next_month.toordinal() - 1)
    run = session.scalar(
        select(WorktimeCalculationRun)
        .join(
            WorktimeResultSheet,
            WorktimeResultSheet.run_id == WorktimeCalculationRun.run_id,
        )
        .where(
            WorktimeCalculationRun.company_id == company_id,
            WorktimeCalculationRun.status.in_(("COMPLETED", "PARTIAL")),
            WorktimeCalculationRun.period_end >= range_start,
            WorktimeCalculationRun.period_start <= range_end,
        )
        .order_by(WorktimeCalculationRun.created_at.desc())
        .limit(1)
    )
    person_ids = {employee.attendance_employee_id}
    if employee.attendance_user_id:
        person_ids.add(employee.attendance_user_id)
    person_result = (
        session.scalar(
            select(WorktimePersonResult).where(
                WorktimePersonResult.run_id == run.run_id,
                WorktimePersonResult.employee_id.in_(person_ids),
            )
        )
        if run
        else None
    )
    worktime = None
    if run:
        from .worktime.attendance_merge import (
            apply_approved_leave_days,
            build_approved_leave_daily_row,
            expand_approved_leave_rows,
        )
        from .worktime.export import DAILY_HEADERS

        daily_sheet = session.scalar(
            select(WorktimeResultSheet).where(
                WorktimeResultSheet.run_id == run.run_id,
                WorktimeResultSheet.sheet_key == "daily",
            )
        )
        leave_sheet = session.scalar(
            select(WorktimeResultSheet).where(
                WorktimeResultSheet.run_id == run.run_id,
                WorktimeResultSheet.sheet_key == "leave",
            )
        )
        daily_columns = (
            list(daily_sheet.columns)
            if daily_sheet and daily_sheet.columns
            else list(DAILY_HEADERS)
            if leave_sheet
            else []
        )
        daily_rows: list[list[Any]] = []
        if daily_sheet:
            for row in daily_sheet.rows or []:
                name = str(row[0] or "") if len(row) > 0 else ""
                if not (
                    name == employee.employee_name
                    or name.startswith(f"{employee.employee_name}-")
                ):
                    continue
                row_date = str(row[2] or "") if len(row) > 2 else ""
                if row_date and not (
                    range_start.isoformat() <= row_date <= range_end.isoformat()
                ):
                    continue
                display_row = list(row)
                if len(display_row) > 1:
                    display_row[1] = canonical_department_name(display_row[1])
                daily_rows.append(display_row)
        if leave_sheet:
            leave_days_by_date: dict[str, list[Any]] = {}
            for fact in expand_approved_leave_rows(leave_sheet.rows or []):
                if not (range_start <= fact.work_date <= range_end):
                    continue
                if employee.attendance_user_id:
                    belongs = fact.employee_user_id == employee.attendance_user_id
                else:
                    belongs = False
                if not belongs:
                    belongs = fact.name.strip() == employee.employee_name.strip()
                if belongs:
                    leave_days_by_date.setdefault(
                        fact.work_date.isoformat(),
                        [],
                    ).append(fact)
            row_by_date = {
                str(row[2] or ""): row
                for row in daily_rows
                if len(row) > 2
            }
            for work_date, facts in leave_days_by_date.items():
                existing_row = row_by_date.get(work_date)
                if existing_row is not None:
                    apply_approved_leave_days(existing_row, facts)
                    continue
                display_name = (
                    (str(daily_rows[0][0]) if daily_rows else "")
                    or employee.employee_name
                    or facts[0].name
                )
                synthetic = build_approved_leave_daily_row(
                    column_count=len(daily_columns),
                    display_name=display_name,
                    department=canonical_department_name(
                        employee.department_name or facts[0].department
                    ),
                    leave_days=facts,
                )
                daily_rows.append(synthetic)
                row_by_date[work_date] = synthetic
            daily_rows.sort(
                key=lambda row: str(row[2] or ""),
                reverse=True,
            )
        worktime = {
            "run_id": run.run_id,
            "period": {
                "start_date": run.period_start.isoformat(),
                "end_date": run.period_end.isoformat(),
            },
            "status": run.status,
            "warnings": list(run.warnings or []),
            "metrics": person_result.metrics if person_result else {},
            "daily_columns": daily_columns,
            "daily_rows": daily_rows,
        }

    employee_payload = _employee_dict(employee)
    if not employee_payload["job_title"] and person_result:
        employee_payload["job_title"] = person_result.job_title or ""
    return {
        "employee": employee_payload,
        "attendance": {
            "in_attendance": employee.in_attendance,
            "attendance_group_id": employee.attendance_group_id,
            "attendance_group_name": group.group_name if group else "",
            "shift_id": employee.shift_id,
            "shift_name": shift.shift_name if shift else "",
            "shift_rules": shift.rules if shift else {},
            "personnel_group_code": employee.personnel_group_code,
            "rule": {
                "binding_id": binding.binding_id,
                "priority": binding.priority,
                "effective_from": binding.effective_from.isoformat(),
                "effective_to": binding.effective_to.isoformat()
                if binding.effective_to
                else None,
                "rule_id": rule.rule_id,
                "rule_name": rule.rule_name,
                "version": rule.version,
                "status": rule.status,
            }
            if binding and rule
            else None,
        },
        "worktime": worktime,
    }


@router.patch("/companies/{company_id}/employees/{employee_id}/profile")
def update_employee_profile(
    company_id: str,
    employee_id: str,
    payload: EmployeeProfileUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:personnel-group:manage")
    require_company(principal, company_id)
    employee = session.scalar(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.attendance_employee_id == employee_id,
        )
    )
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=400, detail="no profile fields supplied")
    if values.get("department_name"):
        values["department_name"] = canonical_department_name(
            values["department_name"]
        )
    before = {key: getattr(employee, key) for key in values}
    for key, value in values.items():
        setattr(employee, key, value)
    employee.source_updated_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="employee.profile.update",
        object_type="employee_snapshot",
        object_id=employee_id,
        detail={"before": before, "after": values},
    )
    session.commit()
    return _employee_dict(employee)


@router.patch("/companies/{company_id}/employees/{employee_id}")
def update_employee_assignment(
    company_id: str,
    employee_id: str,
    payload: EmployeeAssignmentUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:personnel-group:manage")
    require_company(principal, company_id)
    employee = session.scalar(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.attendance_employee_id == employee_id,
        )
    )
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    values = payload.model_dump(exclude_none=True)
    if not values:
        raise HTTPException(status_code=400, detail="no assignment fields supplied")
    if "attendance_group_id" in values:
        group = session.scalar(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == company_id,
                AttendanceGroupSnapshot.attendance_group_id
                == values["attendance_group_id"],
            )
        )
        if not group:
            raise HTTPException(
                status_code=400,
                detail="attendance group does not belong to company",
            )
    if "shift_id" in values:
        shift = session.scalar(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == company_id,
                ShiftSnapshot.shift_id == values["shift_id"],
            )
        )
        if not shift:
            raise HTTPException(
                status_code=400,
                detail="shift does not belong to company",
            )
    before = {
        "attendance_group_id": employee.attendance_group_id,
        "shift_id": employee.shift_id,
        "personnel_group_code": employee.personnel_group_code,
    }
    for key, value in values.items():
        setattr(employee, key, value)
    if "attendance_group_id" in values:
        employee.in_attendance = True
    employee.source_updated_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="employee.assignment.update",
        object_type="employee_snapshot",
        object_id=employee_id,
        detail={"before": before, "after": values},
    )
    session.commit()
    return _employee_dict(employee)


@router.delete("/companies/{company_id}/employees/{employee_id}/assignment")
def remove_employee_assignment(
    company_id: str,
    employee_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:personnel-group:manage")
    require_company(principal, company_id)
    employee = session.scalar(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.attendance_employee_id == employee_id,
        )
    )
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    before = {
        "in_attendance": employee.in_attendance,
        "attendance_group_id": employee.attendance_group_id,
        "shift_id": employee.shift_id,
        "personnel_group_code": employee.personnel_group_code,
    }
    employee.in_attendance = False
    employee.attendance_group_id = None
    employee.shift_id = "UNASSIGNED"
    employee.personnel_group_code = "UNASSIGNED"
    employee.source_updated_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="employee.assignment.remove",
        object_type="employee_snapshot",
        object_id=employee_id,
        detail={
            "before": before,
            "after": {
                "in_attendance": False,
                "attendance_group_id": None,
                "shift_id": "UNASSIGNED",
                "personnel_group_code": "UNASSIGNED",
            },
        },
    )
    session.commit()
    return _employee_dict(employee)


@router.get("/companies/{company_id}/shifts")
def list_shifts(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:shift:read")
    require_company(principal, company_id)
    rows = session.scalars(
        select(ShiftSnapshot)
        .where(ShiftSnapshot.company_id == company_id)
        .order_by(ShiftSnapshot.shift_name)
    ).all()
    return [
        {
            "shift_id": item.shift_id,
            "shift_name": item.shift_name,
            "rules": item.rules,
            "source_updated_at": item.source_updated_at,
        }
        for item in rows
    ]


@router.get("/companies/{company_id}/attendance-group-shifts")
def list_attendance_group_shifts(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:group:read")
    require_company(principal, company_id)
    groups = session.scalars(
        select(AttendanceGroupSnapshot)
        .where(AttendanceGroupSnapshot.company_id == company_id)
        .order_by(AttendanceGroupSnapshot.group_name)
    ).all()
    shifts = {
        item.shift_id: item
        for item in session.scalars(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == company_id
            )
        ).all()
    }
    mappings = session.scalars(
        select(AttendanceGroupShiftSnapshot).where(
            AttendanceGroupShiftSnapshot.company_id == company_id
        )
    ).all()
    employees = session.scalars(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.status == "ACTIVE",
            EmployeeSnapshot.in_attendance.is_(True),
        )
    ).all()
    active_bindings = session.scalars(
        select(RuleBinding).where(
            RuleBinding.company_id == company_id,
            RuleBinding.status == "ACTIVE",
        )
    ).all()
    group_shift_ids: dict[str, set[str]] = defaultdict(set)
    for item in mappings:
        group_shift_ids[item.attendance_group_id].add(item.shift_id)
    for employee in employees:
        if employee.attendance_group_id and employee.shift_id != "UNASSIGNED":
            group_shift_ids[employee.attendance_group_id].add(employee.shift_id)
    for binding in active_bindings:
        group_shift_ids[binding.attendance_group_id].add(binding.shift_id)
    personnel_codes: dict[tuple[str, str], set[str]] = defaultdict(set)
    for employee in employees:
        if (
            employee.attendance_group_id
            and employee.shift_id != "UNASSIGNED"
            and employee.personnel_group_code != "UNASSIGNED"
        ):
            personnel_codes[
                (employee.attendance_group_id, employee.shift_id)
            ].add(employee.personnel_group_code)
    for binding in active_bindings:
        personnel_codes[
            (binding.attendance_group_id, binding.shift_id)
        ].add(binding.personnel_group_code)
    result = []
    for group in groups:
        shift_rows = []
        for shift_id in sorted(group_shift_ids.get(group.attendance_group_id, set())):
            shift = shifts.get(shift_id)
            shift_rows.append(
                {
                    "shift_id": shift_id,
                    "shift_name": shift.shift_name if shift else shift_id,
                    "personnel_group_codes": sorted(
                        personnel_codes.get(
                            (group.attendance_group_id, shift_id),
                            set(),
                        )
                    ),
                }
            )
        result.append(
            {
                "attendance_group_id": group.attendance_group_id,
                "group_name": group.group_name,
                "shifts": shift_rows,
            }
        )
    return result


@router.post("/companies/{company_id}/rules", status_code=status.HTTP_201_CREATED)
def create_rule(
    company_id: str,
    payload: RuleCreate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:rule:create")
    require_company(principal, company_id)
    _company(session, company_id)
    if session.get(ScheduleRule, payload.rule_id):
        raise HTTPException(status_code=409, detail="rule already exists")
    rule_name = payload.rule_name.strip()
    if not rule_name:
        raise HTTPException(status_code=400, detail="规则名称不能为空")
    duplicate_name = session.scalar(
        select(ScheduleRule).where(
            ScheduleRule.company_id == company_id,
            ScheduleRule.rule_name == rule_name,
        )
    )
    if duplicate_name:
        raise HTTPException(
            status_code=409,
            detail=f"同一公司内规则名称已存在：{rule_name}",
        )
    rule = ScheduleRule(
        rule_id=payload.rule_id,
        company_id=company_id,
        rule_code=payload.rule_code,
        rule_name=rule_name,
        definition=payload.definition.model_dump(mode="json"),
        note=payload.note,
        status=payload.status,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        created_by=principal.display_name or principal.portal_uid,
        updated_by=principal.display_name or principal.portal_uid,
    )
    session.add(rule)
    _audit(
        session,
        principal,
        company_id=company_id,
        action="rule.create",
        object_type="schedule_rule",
        object_id=rule.rule_id,
        detail={"rule_code": rule.rule_code, "status": rule.status},
    )
    session.commit()
    return RuleRead.model_validate(rule).model_dump()


@router.get("/companies/{company_id}/rules")
def list_rules(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:rule:read")
    require_company(principal, company_id)
    rows = session.scalars(
        select(ScheduleRule)
        .where(ScheduleRule.company_id == company_id)
        .order_by(ScheduleRule.rule_code, ScheduleRule.version.desc())
    ).all()
    return [RuleRead.model_validate(item).model_dump() for item in rows]


@router.get("/companies/{company_id}/rules/{rule_id}")
def get_rule_detail(
    company_id: str,
    rule_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:rule:read")
    require_company(principal, company_id)
    rule = session.get(ScheduleRule, rule_id)
    if not rule or rule.company_id != company_id:
        raise HTTPException(status_code=404, detail="rule not found")
    return {
        **RuleRead.model_validate(rule).model_dump(),
        "change_log": _change_log(
            session,
            object_type="schedule_rule",
            object_id=rule_id,
        ),
    }


@router.patch("/companies/{company_id}/rules/{rule_id}")
def update_rule(
    company_id: str,
    rule_id: str,
    payload: RuleUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:rule:create")
    require_company(principal, company_id)
    rule = session.get(ScheduleRule, rule_id)
    if not rule or rule.company_id != company_id:
        raise HTTPException(status_code=404, detail="rule not found")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=400, detail="no rule fields supplied")
    if "rule_code" in values:
        duplicate = session.scalar(
            select(ScheduleRule).where(
                ScheduleRule.company_id == company_id,
                ScheduleRule.rule_code == values["rule_code"],
                ScheduleRule.rule_id != rule_id,
            )
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="rule_code already exists")
    if "rule_name" in values:
        rule_name = values["rule_name"].strip()
        if not rule_name:
            raise HTTPException(status_code=400, detail="规则名称不能为空")
        values["rule_name"] = rule_name
        duplicate_name = session.scalar(
            select(ScheduleRule).where(
                ScheduleRule.company_id == company_id,
                ScheduleRule.rule_name == rule_name,
                ScheduleRule.rule_id != rule_id,
            )
        )
        if duplicate_name:
            raise HTTPException(
                status_code=409,
                detail=f"同一公司内规则名称已存在：{rule_name}",
            )
    if "definition" in values:
        if payload.definition is None:
            raise HTTPException(status_code=400, detail="definition is required")
        values["definition"] = payload.definition.model_dump(mode="json")
    if "note" in values and values["note"] is None:
        values["note"] = ""
    for key, value in values.items():
        setattr(rule, key, value)
    rule.version += 1
    rule.updated_by = principal.display_name or principal.portal_uid
    rule.updated_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="rule.update",
        object_type="schedule_rule",
        object_id=rule_id,
        detail={"fields": list(values), "version": rule.version},
    )
    session.commit()
    return RuleRead.model_validate(rule).model_dump()


@router.delete("/companies/{company_id}/rules/{rule_id}")
def delete_rule(
    company_id: str,
    rule_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:rule:create")
    require_company(principal, company_id)
    rule = session.get(ScheduleRule, rule_id)
    if not rule or rule.company_id != company_id:
        raise HTTPException(status_code=404, detail="rule not found")
    binding_count = len(
        session.scalars(
            select(RuleBinding).where(
                RuleBinding.company_id == company_id,
                RuleBinding.rule_id == rule_id,
            )
        ).all()
    )
    if binding_count:
        raise HTTPException(
            status_code=409,
            detail=f"rule is referenced by {binding_count} binding(s)",
        )
    _audit(
        session,
        principal,
        company_id=company_id,
        action="rule.delete",
        object_type="schedule_rule",
        object_id=rule_id,
        detail={"rule_code": rule.rule_code},
    )
    session.delete(rule)
    session.commit()
    return {"deleted": True, "rule_id": rule_id}


def _validate_binding_references(
    session: Session,
    company_id: str,
    *,
    attendance_group_id: str,
    shift_id: str,
    rule_id: str,
) -> None:
    group = session.scalar(
        select(AttendanceGroupSnapshot).where(
            AttendanceGroupSnapshot.company_id == company_id,
            AttendanceGroupSnapshot.attendance_group_id
            == attendance_group_id,
        )
    )
    if not group:
        raise HTTPException(
            status_code=400,
            detail="attendance group does not belong to company",
        )
    shift = session.scalar(
        select(ShiftSnapshot).where(
            ShiftSnapshot.company_id == company_id,
            ShiftSnapshot.shift_id == shift_id,
        )
    )
    if not shift:
        raise HTTPException(
            status_code=400,
            detail="shift does not belong to company",
        )
    rule = session.get(ScheduleRule, rule_id)
    if not rule or rule.company_id != company_id:
        raise HTTPException(
            status_code=400,
            detail="rule does not belong to company",
        )


def _assign_placeholder_employees(
    session: Session,
    company_id: str,
    binding: RuleBinding,
) -> int:
    employees = session.scalars(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.attendance_group_id
            == binding.attendance_group_id,
            EmployeeSnapshot.shift_id == binding.shift_id,
            EmployeeSnapshot.status == "ACTIVE",
            EmployeeSnapshot.in_attendance.is_(True),
            or_(
                EmployeeSnapshot.personnel_group_code == "UNASSIGNED",
                EmployeeSnapshot.personnel_group_code.like("AUTO\\_%", escape="\\"),
            ),
        )
    ).all()
    for employee in employees:
        employee.personnel_group_code = binding.personnel_group_code
        employee.source_updated_at = utc_now()
    return len(employees)


@router.post("/companies/{company_id}/rule-bindings", status_code=201)
def create_binding(
    company_id: str,
    payload: BindingCreate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:binding:manage")
    require_company(principal, company_id)
    _company(session, company_id)
    _validate_binding_references(
        session,
        company_id,
        attendance_group_id=payload.attendance_group_id,
        shift_id=payload.shift_id,
        rule_id=payload.rule_id,
    )
    if session.get(RuleBinding, payload.binding_id):
        raise HTTPException(status_code=409, detail="binding already exists")
    binding = RuleBinding(
        binding_id=payload.binding_id,
        company_id=company_id,
        attendance_group_id=payload.attendance_group_id,
        personnel_group_code=payload.personnel_group_code,
        shift_id=payload.shift_id,
        rule_id=payload.rule_id,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        priority=payload.priority,
        note=payload.note,
        created_by=principal.display_name or principal.portal_uid,
        updated_by=principal.display_name or principal.portal_uid,
    )
    session.add(binding)
    session.flush()
    assigned_count = _assign_placeholder_employees(
        session,
        company_id,
        binding,
    )
    binding.updated_by = principal.display_name or principal.portal_uid
    binding.updated_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="binding.create",
        object_type="rule_binding",
        object_id=binding.binding_id,
        detail={
            "attendance_group_id": binding.attendance_group_id,
            "personnel_group_code": binding.personnel_group_code,
            "shift_id": binding.shift_id,
            "rule_id": binding.rule_id,
            "assigned_employee_count": assigned_count,
        },
    )
    session.commit()
    return {
        **_binding_dict(binding),
        "assigned_employee_count": assigned_count,
    }


@router.get("/companies/{company_id}/rule-bindings")
def list_bindings(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:binding:read")
    require_company(principal, company_id)
    rows = session.scalars(
        select(RuleBinding)
        .where(RuleBinding.company_id == company_id)
        .order_by(
            RuleBinding.attendance_group_id,
            RuleBinding.personnel_group_code,
            RuleBinding.shift_id,
        )
    ).all()
    return [_binding_dict(item) for item in rows]


@router.get("/companies/{company_id}/rule-bindings/{binding_id}")
def get_binding_detail(
    company_id: str,
    binding_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:binding:read")
    require_company(principal, company_id)
    binding = session.get(RuleBinding, binding_id)
    if not binding or binding.company_id != company_id:
        raise HTTPException(status_code=404, detail="binding not found")
    return {
        **_binding_dict(binding),
        "change_log": _change_log(
            session,
            object_type="rule_binding",
            object_id=binding_id,
        ),
    }


@router.patch("/companies/{company_id}/rule-bindings/{binding_id}")
def update_binding(
    company_id: str,
    binding_id: str,
    payload: BindingUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:binding:manage")
    require_company(principal, company_id)
    binding = session.get(RuleBinding, binding_id)
    if not binding or binding.company_id != company_id:
        raise HTTPException(status_code=404, detail="binding not found")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=400, detail="no binding fields supplied")
    if "note" in values and values["note"] is None:
        values["note"] = ""
    for key, value in values.items():
        setattr(binding, key, value)
    _validate_binding_references(
        session,
        company_id,
        attendance_group_id=binding.attendance_group_id,
        shift_id=binding.shift_id,
        rule_id=binding.rule_id,
    )
    assigned_count = _assign_placeholder_employees(
        session,
        company_id,
        binding,
    )
    _audit(
        session,
        principal,
        company_id=company_id,
        action="binding.update",
        object_type="rule_binding",
        object_id=binding_id,
        detail={
            "fields": list(values),
            "assigned_employee_count": assigned_count,
        },
    )
    session.commit()
    return {
        **_binding_dict(binding),
        "assigned_employee_count": assigned_count,
    }


@router.delete("/companies/{company_id}/rule-bindings/{binding_id}")
def delete_binding(
    company_id: str,
    binding_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:binding:manage")
    require_company(principal, company_id)
    binding = session.get(RuleBinding, binding_id)
    if not binding or binding.company_id != company_id:
        raise HTTPException(status_code=404, detail="binding not found")
    _audit(
        session,
        principal,
        company_id=company_id,
        action="binding.delete",
        object_type="rule_binding",
        object_id=binding_id,
        detail={
            "attendance_group_id": binding.attendance_group_id,
            "personnel_group_code": binding.personnel_group_code,
            "shift_id": binding.shift_id,
            "rule_id": binding.rule_id,
        },
    )
    session.delete(binding)
    session.commit()
    return {"deleted": True, "binding_id": binding_id}


@router.get("/companies/{company_id}/calendar")
def list_calendar(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:calendar:read")
    require_company(principal, company_id)
    rows = session.scalars(
        select(CompanyCalendarDate)
        .where(CompanyCalendarDate.company_id == company_id)
        .order_by(CompanyCalendarDate.work_date)
    ).all()
    return [
        {
            "id": item.id,
            "work_date": item.work_date,
            "day_type": item.day_type,
            "name": item.name,
            "scope_type": item.scope_type,
            "scopes": item.scopes or [],
            "updated_at": item.updated_at,
        }
        for item in rows
    ]


def _validate_calendar_scopes(
    session: Session,
    company_id: str,
    scopes: list[dict[str, Any]],
) -> None:
    if not scopes:
        return
    group_ids = {item["attendance_group_id"] for item in scopes}
    shift_ids = {item["shift_id"] for item in scopes}
    existing_groups = {
        item.attendance_group_id
        for item in session.scalars(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == company_id,
                AttendanceGroupSnapshot.attendance_group_id.in_(group_ids),
            )
        ).all()
    }
    existing_shifts = {
        item.shift_id
        for item in session.scalars(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == company_id,
                ShiftSnapshot.shift_id.in_(shift_ids),
            )
        ).all()
    }
    missing_groups = sorted(group_ids - existing_groups)
    missing_shifts = sorted(shift_ids - existing_shifts)
    if missing_groups or missing_shifts:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "calendar scope references unknown group or shift",
                "missing_group_ids": missing_groups,
                "missing_shift_ids": missing_shifts,
            },
        )


def _apply_calendar_payload(
    row: CompanyCalendarDate,
    item,
) -> None:
    row.day_type = item.day_type
    row.name = item.name
    row.scope_type = item.scope_type
    row.scopes = [scope.model_dump() for scope in item.scopes]
    row.updated_at = utc_now()


def _calendar_scope_key(
    scope_type: str,
    scopes: list[dict[str, Any]],
) -> str:
    if scope_type == "COMPANY" or not scopes:
        return "COMPANY"
    pairs = sorted(
        {
            f"{scope.get('attendance_group_id', '')}::{scope.get('shift_id', '')}"
            for scope in scopes
        }
    )
    return "|".join(pairs)


def _calendar_applies_to_employee(
    row: CompanyCalendarDate,
    employee: EmployeeSnapshot,
) -> bool:
    if row.scope_type == "COMPANY":
        return True
    return any(
        scope.get("attendance_group_id") == employee.attendance_group_id
        and scope.get("shift_id") == employee.shift_id
        for scope in (row.scopes or [])
    )


def _calendar_overlap_warning(
    session: Session,
    company_id: str,
    work_date: date,
    scope_type: str,
    scopes: list[dict[str, Any]],
    existing_rows: list[CompanyCalendarDate],
    *,
    exclude_id: int | None = None,
) -> dict[str, Any] | None:
    incoming = CompanyCalendarDate(
        company_id=company_id,
        work_date=work_date,
        day_type="STATUTORY_HOLIDAY",
        name="",
        scope_type=scope_type,
        scopes=scopes,
    )
    rows = [
        row
        for row in existing_rows
        if row.work_date == work_date and row.id != exclude_id
    ]
    if not rows:
        return None
    employees = session.scalars(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.in_attendance.is_(True),
        )
    ).all()
    overlaps = [
        employee.employee_name
        for employee in employees
        if _calendar_applies_to_employee(incoming, employee)
        and any(_calendar_applies_to_employee(row, employee) for row in rows)
    ]
    if not overlaps:
        return None
    return {
        "work_date": work_date.isoformat(),
        "overlapping_employee_count": len(overlaps),
        "employee_names": overlaps[:10],
        "message": f"{work_date.isoformat()} 已有 {len(overlaps)} 名员工命中其他假日方案；保存后以最后一次修改为准。",
    }


def _holiday_update_preview(
    session: Session,
    company_id: str,
    payload: HolidayUpdateRequest,
) -> dict[str, Any]:
    try:
        proposed = holiday_items(payload.country, payload.year)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    dates = [date.fromisoformat(item["work_date"]) for item in proposed]
    existing = {
        item.work_date: item
        for item in session.scalars(
            select(CompanyCalendarDate).where(
                CompanyCalendarDate.company_id == company_id,
                CompanyCalendarDate.work_date.in_(dates),
                CompanyCalendarDate.scope_type == "COMPANY",
            )
        ).all()
    }
    rows: list[dict[str, Any]] = []
    for item in proposed:
        work_date = date.fromisoformat(item["work_date"])
        current = existing.get(work_date)
        unchanged = bool(
            current
            and current.day_type == item["day_type"]
            and current.name == item["name"]
            and current.scope_type == "COMPANY"
            and not (current.scopes or [])
        )
        rows.append(
            {
                **item,
                "action": (
                    "SKIP"
                    if unchanged
                    else ("UPDATE" if current else "CREATE")
                ),
                "current": (
                    {
                        "id": current.id,
                        "day_type": current.day_type,
                        "name": current.name,
                        "scope_type": current.scope_type,
                        "scopes": current.scopes or [],
                    }
                    if current
                    else None
                ),
            }
        )
    return {
        "country": payload.country,
        "country_name": "中国",
        "year": payload.year,
        "source": HOLIDAY_SOURCES[payload.country],
        "summary": {
            "create": sum(item["action"] == "CREATE" for item in rows),
            "update": sum(item["action"] == "UPDATE" for item in rows),
            "skip": sum(item["action"] == "SKIP" for item in rows),
            "total": len(rows),
        },
        "items": rows,
    }


@router.post("/companies/{company_id}/calendar/holiday-update-preview")
def preview_holiday_update(
    company_id: str,
    payload: HolidayUpdateRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:read")
    require_company(principal, company_id)
    _company(session, company_id)
    return _holiday_update_preview(session, company_id, payload)


@router.post("/companies/{company_id}/calendar/holiday-update")
def apply_holiday_update(
    company_id: str,
    payload: HolidayUpdateRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:manage")
    require_company(principal, company_id)
    _company(session, company_id)
    preview = _holiday_update_preview(session, company_id, payload)
    existing = {
        item.work_date: item
        for item in session.scalars(
            select(CompanyCalendarDate).where(
                CompanyCalendarDate.company_id == company_id,
                CompanyCalendarDate.work_date.in_(
                    [
                        date.fromisoformat(item["work_date"])
                        for item in preview["items"]
                    ]
                ),
                CompanyCalendarDate.scope_type == "COMPANY",
            )
        ).all()
    }
    changed_dates: list[str] = []
    for item in preview["items"]:
        if item["action"] == "SKIP":
            continue
        work_date = date.fromisoformat(item["work_date"])
        row = existing.get(work_date)
        if not row:
            session.add(
                CompanyCalendarDate(
                    company_id=company_id,
                    work_date=work_date,
                    day_type=item["day_type"],
                    name=item["name"],
                    scope_type="COMPANY",
                    scopes=[],
                )
            )
        else:
            row.day_type = item["day_type"]
            row.name = item["name"]
            row.scope_type = "COMPANY"
            row.scopes = []
            row.updated_at = utc_now()
        changed_dates.append(item["work_date"])
    _audit(
        session,
        principal,
        company_id=company_id,
        action="calendar.holiday.update",
        object_type="company_calendar_date",
        object_id=f"{payload.country}-{payload.year}",
        detail={
            "country": payload.country,
            "year": payload.year,
            "source": preview["source"],
            "summary": preview["summary"],
            "changed_dates": changed_dates,
        },
    )
    session.commit()
    return {
        **preview,
        "applied": True,
        "changed_count": len(changed_dates),
        "changed_dates": changed_dates,
    }


@router.post("/companies/{company_id}/calendar")
def upsert_calendar(
    company_id: str,
    payload: CalendarDateBatch,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:manage")
    require_company(principal, company_id)
    _company(session, company_id)
    existing_rows = list(
        session.scalars(
            select(CompanyCalendarDate).where(
                CompanyCalendarDate.company_id == company_id
            )
        ).all()
    )
    warnings: list[dict[str, Any]] = []
    for item in payload.items:
        scope_values = [scope.model_dump() for scope in item.scopes]
        _validate_calendar_scopes(session, company_id, scope_values)
        scope_key = _calendar_scope_key(item.scope_type, scope_values)
        row = next(
            (
                current
                for current in existing_rows
                if current.work_date == item.work_date
                and _calendar_scope_key(
                    current.scope_type, current.scopes or []
                )
                == scope_key
            ),
            None,
        )
        if row:
            _apply_calendar_payload(row, item)
        else:
            warning = _calendar_overlap_warning(
                session,
                company_id,
                item.work_date,
                item.scope_type,
                scope_values,
                existing_rows,
            )
            if warning:
                warnings.append(warning)
            row = CompanyCalendarDate(
                company_id=company_id,
                work_date=item.work_date,
                day_type=item.day_type,
                name=item.name,
            )
            _apply_calendar_payload(row, item)
            session.add(row)
            existing_rows.append(row)
    session.commit()
    return {"upserted": len(payload.items), "warnings": warnings}


@router.put("/companies/{company_id}/calendar/{calendar_id}")
def update_calendar(
    company_id: str,
    calendar_id: int,
    payload: CalendarDateUpsert,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:manage")
    require_company(principal, company_id)
    row = session.get(CompanyCalendarDate, calendar_id)
    if not row or row.company_id != company_id:
        raise HTTPException(status_code=404, detail="calendar event not found")
    _validate_calendar_scopes(
        session,
        company_id,
        [scope.model_dump() for scope in payload.scopes],
    )
    scope_values = [scope.model_dump() for scope in payload.scopes]
    target_key = _calendar_scope_key(payload.scope_type, scope_values)
    same_date_rows = list(
        session.scalars(
            select(CompanyCalendarDate).where(
                CompanyCalendarDate.company_id == company_id,
                CompanyCalendarDate.work_date == payload.work_date,
                CompanyCalendarDate.id != row.id,
            )
        ).all()
    )
    duplicate = next(
        (
            item
            for item in same_date_rows
            if _calendar_scope_key(item.scope_type, item.scopes or [])
            == target_key
        ),
        None,
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="same scope already has a holiday rule on this date",
        )
    warning = _calendar_overlap_warning(
        session,
        company_id,
        payload.work_date,
        payload.scope_type,
        scope_values,
        same_date_rows,
        exclude_id=row.id,
    )
    row.work_date = payload.work_date
    _apply_calendar_payload(row, payload)
    _audit(
        session,
        principal,
        company_id=company_id,
        action="calendar.update",
        object_type="company_calendar_date",
        object_id=str(row.id),
        detail={"work_date": row.work_date.isoformat(), "name": row.name},
    )
    session.commit()
    return {
        "id": row.id,
        "work_date": row.work_date,
        "day_type": row.day_type,
        "name": row.name,
        "scope_type": row.scope_type,
        "scopes": row.scopes or [],
        "updated_at": row.updated_at,
        "warnings": [warning] if warning else [],
    }


@router.delete("/companies/{company_id}/calendar/{calendar_id}")
def delete_calendar(
    company_id: str,
    calendar_id: int,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:manage")
    require_company(principal, company_id)
    row = session.get(CompanyCalendarDate, calendar_id)
    if not row or row.company_id != company_id:
        raise HTTPException(status_code=404, detail="calendar event not found")
    _audit(
        session,
        principal,
        company_id=company_id,
        action="calendar.delete",
        object_type="company_calendar_date",
        object_id=str(row.id),
        detail={"work_date": row.work_date.isoformat(), "name": row.name},
    )
    session.delete(row)
    session.commit()
    return {"deleted": True, "id": calendar_id}


def _calendar_sync_plan(
    session: Session,
    source_company_id: str,
    payload: CalendarSyncRequest,
) -> list[dict[str, Any]]:
    source_rows = session.scalars(
        select(CompanyCalendarDate)
        .where(
            CompanyCalendarDate.company_id == source_company_id,
            CompanyCalendarDate.id.in_(payload.calendar_ids),
        )
        .order_by(CompanyCalendarDate.work_date)
    ).all()
    if len(source_rows) != len(set(payload.calendar_ids)):
        raise HTTPException(status_code=404, detail="some calendar events do not exist")

    source_groups = {
        item.attendance_group_id: item.group_name
        for item in session.scalars(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == source_company_id
            )
        ).all()
    }
    source_shifts = {
        item.shift_id: item.shift_name
        for item in session.scalars(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == source_company_id
            )
        ).all()
    }
    target_companies = {
        item.company_id: item.company_name
        for item in session.scalars(
            select(AttendanceCompany).where(
                AttendanceCompany.company_id.in_(payload.target_company_ids)
            )
        ).all()
    }
    if len(target_companies) != len(set(payload.target_company_ids)):
        raise HTTPException(status_code=404, detail="some target companies do not exist")

    plan: list[dict[str, Any]] = []
    for target_company_id, target_company_name in target_companies.items():
        target_groups = {
            item.group_name: item.attendance_group_id
            for item in session.scalars(
                select(AttendanceGroupSnapshot).where(
                    AttendanceGroupSnapshot.company_id == target_company_id
                )
            ).all()
        }
        target_shifts = {
            item.shift_name: item.shift_id
            for item in session.scalars(
                select(ShiftSnapshot).where(
                    ShiftSnapshot.company_id == target_company_id
                )
            ).all()
        }
        for source in source_rows:
            existing_rows = list(
                session.scalars(
                    select(CompanyCalendarDate).where(
                        CompanyCalendarDate.company_id == target_company_id,
                        CompanyCalendarDate.work_date == source.work_date,
                    )
                ).all()
            )
            target_scopes: list[dict[str, str]] = []
            reasons: list[str] = []
            if source.scope_type == "GROUP_SHIFT":
                for scope in source.scopes or []:
                    group_name = source_groups.get(scope["attendance_group_id"])
                    shift_name = source_shifts.get(scope["shift_id"])
                    target_group_id = target_groups.get(group_name or "")
                    target_shift_id = target_shifts.get(shift_name or "")
                    if not target_group_id or not target_shift_id:
                        missing = []
                        if not target_group_id:
                            missing.append(f"考勤组 {group_name or '未知'}")
                        if not target_shift_id:
                            missing.append(f"班次 {shift_name or '未知'}")
                        reasons.append("目标公司缺少" + "、".join(missing))
                    else:
                        target_scopes.append(
                            {
                                "attendance_group_id": target_group_id,
                                "shift_id": target_shift_id,
                            }
                        )
            target_key = _calendar_scope_key(source.scope_type, target_scopes)
            existing = next(
                (
                    row
                    for row in existing_rows
                    if _calendar_scope_key(row.scope_type, row.scopes or [])
                    == target_key
                ),
                None,
            )
            plan.append(
                {
                    "calendar_id": source.id,
                    "work_date": source.work_date.isoformat(),
                    "day_type": source.day_type,
                    "name": source.name,
                    "scope_type": source.scope_type,
                    "target_company_id": target_company_id,
                    "target_company_name": target_company_name,
                    "action": "UPDATE" if existing else "CREATE",
                    "status": "BLOCKED" if reasons else "READY",
                    "reason": "；".join(reasons),
                    "target_scopes": target_scopes,
                }
            )
    return plan


@router.post("/companies/{company_id}/calendar/sync-preview")
def preview_calendar_sync(
    company_id: str,
    payload: CalendarSyncRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:manage")
    require_company(principal, company_id)
    for target_company_id in payload.target_company_ids:
        require_company(principal, target_company_id)
    plan = _calendar_sync_plan(session, company_id, payload)
    return {
        "items": plan,
        "summary": {
            "total": len(plan),
            "ready": sum(item["status"] == "READY" for item in plan),
            "blocked": sum(item["status"] == "BLOCKED" for item in plan),
        },
    }


@router.post("/companies/{company_id}/calendar/sync")
def sync_calendar(
    company_id: str,
    payload: CalendarSyncRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:calendar:manage")
    require_company(principal, company_id)
    for target_company_id in payload.target_company_ids:
        require_company(principal, target_company_id)
    plan = _calendar_sync_plan(session, company_id, payload)
    synced = 0
    skipped = 0
    for item in plan:
        if item["status"] != "READY":
            skipped += 1
            item["status"] = "SKIPPED"
            continue
        source = session.get(CompanyCalendarDate, item["calendar_id"])
        target_key = _calendar_scope_key(source.scope_type, item["target_scopes"])
        target_rows = list(
            session.scalars(
                select(CompanyCalendarDate).where(
                    CompanyCalendarDate.company_id == item["target_company_id"],
                    CompanyCalendarDate.work_date == source.work_date,
                )
            ).all()
        )
        target = next(
            (
                row
                for row in target_rows
                if _calendar_scope_key(row.scope_type, row.scopes or [])
                == target_key
            ),
            None,
        )
        if target is None:
            target = CompanyCalendarDate(
                company_id=item["target_company_id"],
                work_date=source.work_date,
                day_type=source.day_type,
                name=source.name,
                scope_type=source.scope_type,
                scopes=item["target_scopes"],
            )
            session.add(target)
        else:
            target.day_type = source.day_type
            target.name = source.name
            target.scope_type = source.scope_type
            target.scopes = item["target_scopes"]
            target.updated_at = utc_now()
        item["status"] = "SYNCED"
        synced += 1
    _audit(
        session,
        principal,
        company_id=company_id,
        action="calendar.sync",
        object_type="company_calendar_date",
        object_id=",".join(str(item) for item in payload.calendar_ids),
        detail={
            "target_company_ids": payload.target_company_ids,
            "synced": synced,
            "skipped": skipped,
        },
    )
    session.commit()
    return {
        "items": plan,
        "summary": {"total": len(plan), "synced": synced, "skipped": skipped},
    }


@router.post("/companies/{company_id}/adjustments", status_code=201)
def create_adjustment(
    company_id: str,
    payload: ManualOverrideCreate,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:adjustment:create")
    require_company(principal, company_id)
    _company(session, company_id)
    employee = session.scalar(
        select(EmployeeSnapshot).where(
            EmployeeSnapshot.company_id == company_id,
            EmployeeSnapshot.attendance_employee_id
            == payload.attendance_employee_id,
            EmployeeSnapshot.in_attendance.is_(True),
            EmployeeSnapshot.status == "ACTIVE",
        )
    )
    if not employee:
        raise HTTPException(
            status_code=409,
            detail="employee is not currently in an attendance group",
        )
    if payload.status == "APPROVED":
        require_permission(principal, "attendance:adjustment:approve")
    if session.get(ManualScheduleOverride, payload.override_id):
        raise HTTPException(status_code=409, detail="adjustment already exists")
    adjustment = ManualScheduleOverride(
        override_id=payload.override_id,
        company_id=company_id,
        attendance_employee_id=payload.attendance_employee_id,
        date_from=payload.date_from,
        date_to=payload.date_to,
        target_shift_id=payload.target_shift_id,
        reason=payload.reason,
        status=payload.status,
        created_by=principal.portal_uid,
        approved_by=payload.approved_by,
        approved_at=utc_now() if payload.status == "APPROVED" else None,
        allow_holiday_work=payload.allow_holiday_work,
    )
    session.add(adjustment)
    _audit(
        session,
        principal,
        company_id=company_id,
        action="adjustment.create",
        object_type="manual_schedule_override",
        object_id=adjustment.override_id,
        detail={"status": adjustment.status},
    )
    session.commit()
    return {"override_id": adjustment.override_id, "status": adjustment.status}


@router.post("/companies/{company_id}/adjustments/{override_id}/approve")
def approve_adjustment(
    company_id: str,
    override_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:adjustment:approve")
    require_company(principal, company_id)
    adjustment = session.get(ManualScheduleOverride, override_id)
    if not adjustment or adjustment.company_id != company_id:
        raise HTTPException(status_code=404, detail="adjustment not found")
    if adjustment.status != "DRAFT":
        raise HTTPException(
            status_code=409,
            detail="only draft adjustments can be approved",
        )
    adjustment.status = "APPROVED"
    adjustment.approved_by = principal.portal_uid
    adjustment.approved_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="adjustment.approve",
        object_type="manual_schedule_override",
        object_id=adjustment.override_id,
    )
    session.commit()
    return {"override_id": override_id, "status": "APPROVED"}


@router.post("/companies/{company_id}/adjustments/{override_id}/reject")
def reject_adjustment(
    company_id: str,
    override_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:adjustment:approve")
    require_company(principal, company_id)
    adjustment = session.get(ManualScheduleOverride, override_id)
    if not adjustment or adjustment.company_id != company_id:
        raise HTTPException(status_code=404, detail="adjustment not found")
    if adjustment.status != "DRAFT":
        raise HTTPException(
            status_code=409,
            detail="only draft adjustments can be rejected",
        )
    adjustment.status = "REJECTED"
    adjustment.approved_by = principal.portal_uid
    adjustment.approved_at = utc_now()
    _audit(
        session,
        principal,
        company_id=company_id,
        action="adjustment.reject",
        object_type="manual_schedule_override",
        object_id=adjustment.override_id,
        detail={"reason": adjustment.reason},
    )
    session.commit()
    return {"override_id": override_id, "status": "REJECTED"}


@router.post("/companies/{company_id}/adjustments/{override_id}/cancel")
def cancel_adjustment(
    company_id: str,
    override_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:adjustment:approve")
    require_company(principal, company_id)
    adjustment = session.get(ManualScheduleOverride, override_id)
    if not adjustment or adjustment.company_id != company_id:
        raise HTTPException(status_code=404, detail="adjustment not found")
    if adjustment.status != "APPROVED":
        raise HTTPException(
            status_code=409,
            detail="only approved adjustments can be cancelled",
        )
    detail = {
        "attendance_employee_id": adjustment.attendance_employee_id,
        "date_from": adjustment.date_from.isoformat(),
        "date_to": adjustment.date_to.isoformat(),
        "target_shift_id": adjustment.target_shift_id,
        "reason": adjustment.reason,
        "status": adjustment.status,
    }
    adjustment.status = "CANCELLED"
    _audit(
        session,
        principal,
        company_id=company_id,
        action="adjustment.cancel",
        object_type="manual_schedule_override",
        object_id=adjustment.override_id,
        detail=detail,
    )
    session.commit()
    return {"override_id": override_id, "status": "CANCELLED"}


@router.get("/companies/{company_id}/adjustments")
def list_adjustments(
    company_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[dict]:
    require_permission(principal, "attendance:adjustment:read")
    require_company(principal, company_id)
    rows = session.scalars(
        select(ManualScheduleOverride)
        .where(ManualScheduleOverride.company_id == company_id)
        .order_by(
            ManualScheduleOverride.date_from.desc(),
            ManualScheduleOverride.created_at.desc(),
        )
    ).all()
    return [
        {
            "override_id": item.override_id,
            "attendance_employee_id": item.attendance_employee_id,
            "date_from": item.date_from,
            "date_to": item.date_to,
            "target_shift_id": item.target_shift_id,
            "reason": item.reason,
            "status": item.status,
            "created_by": item.created_by,
            "approved_by": item.approved_by,
            "approved_at": item.approved_at,
            "allow_holiday_work": item.allow_holiday_work,
            "created_at": item.created_at,
        }
        for item in rows
    ]


def _applicable_binding(
    bindings: list[RuleBinding],
    employee: EmployeeSnapshot,
    work_date: date,
) -> RuleBinding | None:
    matches = [
        item
        for item in bindings
        if item.status == "ACTIVE"
        and item.attendance_group_id == employee.attendance_group_id
        and item.personnel_group_code == employee.personnel_group_code
        and item.shift_id == employee.shift_id
        and item.effective_from <= work_date
        and (item.effective_to is None or work_date <= item.effective_to)
    ]
    if not matches:
        return None
    highest = max(item.priority for item in matches)
    top = [item for item in matches if item.priority == highest]
    if len(top) > 1:
        raise ValueError("multiple active rule bindings have the same priority")
    return top[0]


def _calendar_item_for_employee(
    rows: list[CompanyCalendarDate],
    employee: EmployeeSnapshot,
) -> tuple[str, str] | None:
    matching = [
        row
        for row in rows
        if row.scope_type == "COMPANY"
        or any(
            scope.get("attendance_group_id") == employee.attendance_group_id
            and scope.get("shift_id") == employee.shift_id
            for scope in (row.scopes or [])
        )
    ]
    if not matching:
        return None
    matching.sort(
        key=lambda row: (
            -(row.updated_at.timestamp() if row.updated_at else 0),
            row.scope_type == "COMPANY",
        )
    )
    selected = matching[0]
    return selected.day_type, selected.name


def _merge_schedule_anomalies(
    anomalies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for item in anomalies:
        key = (
            item.get("code"),
            item.get("employee_id"),
            item.get("technical_detail"),
            item.get("message") if item.get("code") == "RULE_CALCULATION_ERROR" else "",
        )
        current = merged.get(key)
        if current is None:
            entry = dict(item)
            entry["end_date"] = item.get("date")
            entry["date_count"] = 1
            merged[key] = entry
            continue
        current["end_date"] = item.get("date") or current["end_date"]
        current["date_count"] = int(current.get("date_count", 1)) + 1
    return list(merged.values())


@router.post("/schedules/generate", status_code=201)
def generate_schedules(
    payload: ScheduleGenerateRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:generate")
    require_company(principal, payload.company_id)
    _company(session, payload.company_id)

    employees_stmt = select(EmployeeSnapshot).where(
        EmployeeSnapshot.company_id == payload.company_id,
        EmployeeSnapshot.status == "ACTIVE",
        EmployeeSnapshot.in_attendance.is_(True),
    )
    if payload.employee_ids:
        employees_stmt = employees_stmt.where(
            EmployeeSnapshot.attendance_employee_id.in_(payload.employee_ids)
        )
    employees = session.scalars(employees_stmt).all()
    bindings = session.scalars(
        select(RuleBinding).where(
            RuleBinding.company_id == payload.company_id,
            RuleBinding.status == "ACTIVE",
        )
    ).all()
    rules = {
        item.rule_id: item
        for item in session.scalars(
            select(ScheduleRule).where(
                ScheduleRule.company_id == payload.company_id
            )
        ).all()
    }
    group_names = {
        item.attendance_group_id: item.group_name
        for item in session.scalars(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == payload.company_id
            )
        ).all()
    }
    shift_names = {
        item.shift_id: item.shift_name
        for item in session.scalars(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == payload.company_id
            )
        ).all()
    }
    days = month_days(payload.month)
    calendars_by_date: dict[date, list[CompanyCalendarDate]] = defaultdict(list)
    for item in session.scalars(
            select(CompanyCalendarDate).where(
                CompanyCalendarDate.company_id == payload.company_id,
                CompanyCalendarDate.work_date >= days[0],
                CompanyCalendarDate.work_date <= days[-1],
            )
        ).all():
        calendars_by_date[item.work_date].append(item)
    overrides_by_employee: dict[str, list[ManualScheduleOverride]] = defaultdict(list)
    if employees:
        employee_ids = [item.attendance_employee_id for item in employees]
        for item in session.scalars(
            select(ManualScheduleOverride).where(
                ManualScheduleOverride.company_id == payload.company_id,
                ManualScheduleOverride.attendance_employee_id.in_(employee_ids),
                ManualScheduleOverride.status == "APPROVED",
                ManualScheduleOverride.date_from <= days[-1],
                ManualScheduleOverride.date_to >= days[0],
            )
        ).all():
            overrides_by_employee[item.attendance_employee_id].append(item)

    run = ScheduleGenerationRun(
        run_id=str(uuid4()),
        company_id=payload.company_id,
        month=payload.month,
        status="RUNNING",
        employee_count=len(employees),
        generated_by=principal.portal_uid,
    )
    session.add(run)
    session.flush()

    anomalies: list[dict[str, Any]] = []
    schedule_count = 0
    for employee in employees:
        for work_date in days:
            if employee.effective_from and work_date < employee.effective_from:
                continue
            if employee.effective_to and work_date > employee.effective_to:
                continue
            if employee.shift_id in {"9", "UNASSIGNED"}:
                attendance_group_name = group_names.get(
                    employee.attendance_group_id,
                    employee.attendance_group_id,
                )
                shift_name = shift_names.get(
                    employee.shift_id,
                    employee.shift_id,
                )
                anomalies.append(
                    {
                        "employee_id": employee.attendance_employee_id,
                        "employee_name": employee.employee_name,
                        "date": work_date.isoformat(),
                        "code": "BINDING_NOT_FOUND",
                        "attendance_group_id": employee.attendance_group_id,
                        "attendance_group_name": attendance_group_name,
                        "shift_id": employee.shift_id,
                        "shift_name": shift_name,
                        "personnel_group_code": employee.personnel_group_code,
                        "message": (
                            f"员工「{employee.employee_name}」的班次为无效占位值「{shift_name}」，"
                            "本次不会生成排班。请在“考勤与班次 → 人员分配”确认实际工作班次"
                            "并配置对应规则绑定后重新生成。"
                        ),
                        "technical_detail": (
                            f"{employee.attendance_group_id}/"
                            f"{employee.personnel_group_code}/{employee.shift_id}"
                        ),
                    }
                )
                continue
            try:
                binding = _applicable_binding(bindings, employee, work_date)
            except ValueError as exc:
                anomalies.append(
                    {
                        "employee_id": employee.attendance_employee_id,
                        "employee_name": employee.employee_name,
                        "date": work_date.isoformat(),
                        "code": "BINDING_CONFLICT",
                        "attendance_group_id": employee.attendance_group_id,
                        "attendance_group_name": group_names.get(
                            employee.attendance_group_id,
                            employee.attendance_group_id,
                        ),
                        "shift_id": employee.shift_id,
                        "shift_name": shift_names.get(
                            employee.shift_id,
                            employee.shift_id,
                        ),
                        "personnel_group_code": employee.personnel_group_code,
                        "message": (
                            f"员工「{employee.employee_name}」匹配到多条同优先级规则绑定，"
                            "无法确定使用哪条规则。请到规则绑定中调整优先级或结束重复绑定。"
                        ),
                        "technical_detail": str(exc),
                    }
                )
                continue
            if not binding:
                attendance_group_name = group_names.get(
                    employee.attendance_group_id,
                    employee.attendance_group_id,
                )
                shift_name = shift_names.get(
                    employee.shift_id,
                    employee.shift_id,
                )
                anomalies.append(
                    {
                        "employee_id": employee.attendance_employee_id,
                        "employee_name": employee.employee_name,
                        "date": work_date.isoformat(),
                        "code": "BINDING_NOT_FOUND",
                        "attendance_group_id": employee.attendance_group_id,
                        "attendance_group_name": attendance_group_name,
                        "shift_id": employee.shift_id,
                        "shift_name": shift_name,
                        "personnel_group_code": employee.personnel_group_code,
                        "message": (
                            f"员工「{employee.employee_name}」未找到匹配的规则绑定："
                            f"考勤组「{attendance_group_name}」 + 班次「{shift_name}」"
                            f" + 规则分组「{employee.personnel_group_code}」。"
                            "请到“规则绑定”创建或启用对应绑定后重新生成排班。"
                        ),
                        "technical_detail": (
                            f"{employee.attendance_group_id}/"
                            f"{employee.personnel_group_code}/{employee.shift_id}"
                        ),
                    }
                )
                continue

            rule = rules.get(binding.rule_id)
            if (
                not rule
                or rule.status != "ACTIVE"
                or work_date < rule.effective_from
                or (rule.effective_to and work_date > rule.effective_to)
            ):
                anomalies.append(
                    {
                        "employee_id": employee.attendance_employee_id,
                        "employee_name": employee.employee_name,
                        "date": work_date.isoformat(),
                        "code": "RULE_NOT_EFFECTIVE",
                        "rule_id": binding.rule_id,
                        "rule_name": rule.rule_name if rule else binding.rule_id,
                        "message": (
                            f"规则「{rule.rule_name if rule else binding.rule_id}」"
                            "在所选日期未生效或状态不是 ACTIVE。"
                            "请检查规则状态和生效日期后重新生成排班。"
                        ),
                        "technical_detail": binding.rule_id,
                    }
                )
                continue

            manual = next(
                (
                    item
                    for item in overrides_by_employee.get(
                        employee.attendance_employee_id,
                        [],
                    )
                    if item.date_from <= work_date <= item.date_to
                ),
                None,
            )
            manual_value = (
                (manual.target_shift_id, manual.allow_holiday_work)
                if manual
                else None
            )
            try:
                planned = plan_day(
                    RuleDefinition.model_validate(rule.definition),
                    work_date,
                    calendar_item=_calendar_item_for_employee(
                        calendars_by_date.get(work_date, []),
                        employee,
                    ),
                    override=manual_value,
                )
            except ValueError as exc:
                anomalies.append(
                    {
                        "employee_id": employee.attendance_employee_id,
                        "date": work_date.isoformat(),
                        "code": "RULE_CALCULATION_ERROR",
                        "message": str(exc),
                    }
                )
                continue

            if planned.day_state == "REST":
                shift_id = "0"
            elif manual and manual.target_shift_id != "0":
                shift_id = manual.target_shift_id
            else:
                shift_id = binding.shift_id

            session.add(
                DailySchedule(
                    run_id=run.run_id,
                    company_id=payload.company_id,
                    attendance_employee_id=employee.attendance_employee_id,
                    employee_name=employee.employee_name,
                    department_id=employee.department_id,
                    attendance_group_id=employee.attendance_group_id,
                    personnel_group_code=employee.personnel_group_code,
                    rule_id=rule.rule_id,
                    work_date=work_date,
                    day_state=planned.day_state,
                    shift_id=shift_id,
                    day_source=planned.day_source,
                )
            )
            schedule_count += 1

    anomalies = _merge_schedule_anomalies(anomalies)
    run.schedule_count = schedule_count
    run.anomaly_count = len(anomalies)
    run.anomalies = anomalies
    run.status = "COMPLETED_WITH_ANOMALIES" if anomalies else "COMPLETED"
    run.finished_at = utc_now()
    _audit(
        session,
        principal,
        company_id=payload.company_id,
        action="schedule.generate",
        object_type="schedule_generation_run",
        object_id=run.run_id,
        detail={
            "month": run.month,
            "schedule_count": run.schedule_count,
            "anomaly_count": run.anomaly_count,
        },
    )
    session.commit()
    return _run_dict(run)


def _run_dict(run: ScheduleGenerationRun) -> dict:
    return {
        "run_id": run.run_id,
        "company_id": run.company_id,
        "month": run.month,
        "status": run.status,
        "employee_count": run.employee_count,
        "schedule_count": run.schedule_count,
        "anomaly_count": run.anomaly_count,
        "anomalies": run.anomalies,
        "generated_by": run.generated_by,
        "created_at": run.created_at,
        "finished_at": run.finished_at,
    }


def _task_item_dict(
    session: Session,
    item: ScheduleTaskItem,
    *,
    include_anomalies: bool = False,
) -> dict:
    result = {
        "id": item.id,
        "company_id": item.company_id,
        "month": item.month,
        "status": item.status,
        "employee_count": item.employee_count,
        "schedule_count": item.schedule_count,
        "anomaly_count": item.anomaly_count,
        "run_id": item.run_id,
        "error_message": item.error_message,
        "skipped_reason": item.skipped_reason,
        "created_at": item.created_at,
        "started_at": item.started_at,
        "finished_at": item.finished_at,
    }
    if include_anomalies and item.run_id:
        run = session.get(ScheduleGenerationRun, item.run_id)
        result["anomalies"] = run.anomalies if run else []
        result["run_status"] = run.status if run else None
    return result


def _task_dict(
    session: Session,
    task: ScheduleTask,
    *,
    include_items: bool = False,
) -> dict:
    result = {
        "task_id": task.task_id,
        "company_ids": task.company_ids or [],
        "month_from": task.month_from,
        "month_to": task.month_to,
        "scope_type": task.scope_type,
        "attendance_group_ids": task.attendance_group_ids or [],
        "employee_ids": task.employee_ids or [],
        "generation_mode": task.generation_mode,
        "status": task.status,
        "total_companies": task.total_companies,
        "total_months": task.total_months,
        "total_items": task.total_items,
        "completed_items": task.completed_items,
        "skipped_items": task.skipped_items,
        "failed_items": task.failed_items,
        "total_employees": task.total_employees,
        "total_schedules": task.total_schedules,
        "total_anomalies": task.total_anomalies,
        "cancel_requested": task.cancel_requested,
        "created_by": task.created_by,
        "created_by_name": task.created_by_name,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "started_at": task.started_at,
        "finished_at": task.finished_at,
    }
    if include_items:
        items = session.scalars(
            select(ScheduleTaskItem)
            .where(ScheduleTaskItem.task_id == task.task_id)
            .order_by(ScheduleTaskItem.company_id, ScheduleTaskItem.month)
        ).all()
        result["items"] = [
            _task_item_dict(session, item, include_anomalies=True)
            for item in items
        ]
    return result


def _require_task_access(task: ScheduleTask, principal: Principal) -> None:
    allowed = principal.allowed_company_ids
    if "*" in allowed:
        return
    if not set(task.company_ids or []).intersection(allowed):
        raise HTTPException(status_code=403, detail="schedule task is outside data scope")


@router.post("/schedule-tasks", status_code=status.HTTP_201_CREATED)
def create_schedule_task(
    payload: ScheduleTaskCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:generate")
    companies = session.scalars(
        select(AttendanceCompany).where(
            AttendanceCompany.company_id.in_(payload.company_ids),
            AttendanceCompany.status == "ACTIVE",
        )
    ).all()
    found_company_ids = {item.company_id for item in companies}
    missing_company_ids = sorted(set(payload.company_ids) - found_company_ids)
    if missing_company_ids:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "部分公司不存在或未启用",
                "company_ids": missing_company_ids,
            },
        )
    for company_id in payload.company_ids:
        require_company(principal, company_id)

    if payload.scope_type == "GROUP":
        found_groups = set(
            session.scalars(
                select(AttendanceGroupSnapshot.attendance_group_id).where(
                    AttendanceGroupSnapshot.company_id.in_(payload.company_ids),
                    AttendanceGroupSnapshot.attendance_group_id.in_(
                        payload.attendance_group_ids
                    ),
                )
            ).all()
        )
        missing = sorted(set(payload.attendance_group_ids) - found_groups)
        if missing:
            raise HTTPException(
                status_code=400,
                detail={"message": "部分考勤组不属于所选公司", "group_ids": missing},
            )
    if payload.scope_type == "EMPLOYEE":
        found_employees = set(
            session.scalars(
                select(EmployeeSnapshot.attendance_employee_id).where(
                    EmployeeSnapshot.company_id.in_(payload.company_ids),
                    EmployeeSnapshot.attendance_employee_id.in_(
                        payload.employee_ids
                    ),
                    EmployeeSnapshot.status == "ACTIVE",
                    EmployeeSnapshot.in_attendance.is_(True),
                )
            ).all()
        )
        missing = sorted(set(payload.employee_ids) - found_employees)
        if missing:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "部分人员不属于所选公司的考勤成员",
                    "employee_ids": missing,
                },
            )

    months = month_sequence(payload.month_from, payload.month_to)
    task = ScheduleTask(
        task_id=str(uuid4()),
        company_ids=payload.company_ids,
        month_from=payload.month_from,
        month_to=payload.month_to,
        scope_type=payload.scope_type,
        attendance_group_ids=payload.attendance_group_ids,
        employee_ids=payload.employee_ids,
        generation_mode=payload.generation_mode,
        status="QUEUED",
        total_companies=len(payload.company_ids),
        total_months=len(months),
        total_items=len(payload.company_ids) * len(months),
        created_by=principal.portal_uid,
        created_by_name=principal.display_name,
    )
    session.add(task)
    session.flush()
    for company_id in payload.company_ids:
        for month in months:
            session.add(
                ScheduleTaskItem(
                    task_id=task.task_id,
                    company_id=company_id,
                    month=month,
                    status="QUEUED",
                )
            )
    for company_id in payload.company_ids:
        _audit(
            session,
            principal,
            company_id=company_id,
            action="schedule.task.create",
            object_type="schedule_task",
            object_id=task.task_id,
            detail={
                "month_from": payload.month_from,
                "month_to": payload.month_to,
                "scope_type": payload.scope_type,
                "generation_mode": payload.generation_mode,
            },
        )
    session.commit()
    response = _task_dict(session, task, include_items=True)
    background_tasks.add_task(
        run_schedule_task,
        request.app.state.database,
        task.task_id,
    )
    return response


@router.get("/schedule-tasks")
def list_schedule_tasks(
    session: SessionDep,
    principal: PrincipalDep,
    status_value: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=300),
) -> list[dict]:
    require_permission(principal, "attendance:schedule:read")
    statement = select(ScheduleTask)
    if status_value:
        statement = statement.where(ScheduleTask.status == status_value)
    rows = session.scalars(
        statement.order_by(ScheduleTask.created_at.desc()).limit(limit * 3)
    ).all()
    allowed = principal.allowed_company_ids
    if "*" not in allowed:
        rows = [
            item
            for item in rows
            if set(item.company_ids or []).intersection(allowed)
        ]
    return [_task_dict(session, item) for item in rows[:limit]]


@router.get("/schedule-tasks/{task_id}")
def get_schedule_task(
    task_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:read")
    task = session.get(ScheduleTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="schedule task not found")
    _require_task_access(task, principal)
    return _task_dict(session, task, include_items=True)


@router.post("/schedule-tasks/{task_id}/cancel")
def cancel_schedule_task(
    task_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:generate")
    task = session.get(ScheduleTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="schedule task not found")
    _require_task_access(task, principal)
    if task.status in {"COMPLETED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail="task is already finished")
    task.cancel_requested = True
    if task.status == "QUEUED":
        task.status = "CANCELLED"
        task.finished_at = utc_now()
        for item in session.scalars(
            select(ScheduleTaskItem).where(
                ScheduleTaskItem.task_id == task_id,
                ScheduleTaskItem.status == "QUEUED",
            )
        ).all():
            item.status = "CANCELLED"
            item.finished_at = utc_now()
    for company_id in task.company_ids:
        _audit(
            session,
            principal,
            company_id=company_id,
            action="schedule.task.cancel",
            object_type="schedule_task",
            object_id=task.task_id,
            detail={"status": task.status},
        )
    session.commit()
    return _task_dict(session, task, include_items=True)


@router.post("/schedule-tasks/{task_id}/retry-failed")
def retry_failed_schedule_task(
    task_id: str,
    background_tasks: BackgroundTasks,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:generate")
    task = session.get(ScheduleTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="schedule task not found")
    _require_task_access(task, principal)
    failed_items = session.scalars(
        select(ScheduleTaskItem).where(
            ScheduleTaskItem.task_id == task_id,
            ScheduleTaskItem.status == "FAILED",
        )
    ).all()
    if not failed_items:
        raise HTTPException(status_code=409, detail="no failed items to retry")
    for item in failed_items:
        item.status = "QUEUED"
        item.error_message = None
        item.skipped_reason = None
        item.started_at = None
        item.finished_at = None
    task.status = "QUEUED"
    task.cancel_requested = False
    task.finished_at = None
    task.failed_items = 0
    for company_id in task.company_ids:
        _audit(
            session,
            principal,
            company_id=company_id,
            action="schedule.task.retry_failed",
            object_type="schedule_task",
            object_id=task.task_id,
            detail={"retry_item_count": len(failed_items)},
        )
    session.commit()
    background_tasks.add_task(
        run_schedule_task,
        request.app.state.database,
        task.task_id,
    )
    return _task_dict(session, task, include_items=True)


@router.get("/schedules/runs/{run_id}")
def get_schedule_run(
    run_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:read")
    run = session.get(ScheduleGenerationRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="schedule run not found")
    require_company(principal, run.company_id)
    return _run_dict(run)


@router.get("/schedules/runs")
def list_schedule_runs(
    session: SessionDep,
    principal: PrincipalDep,
    company_id: str = Query(...),
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    limit: int = Query(default=20, ge=1, le=200),
) -> list[dict]:
    require_permission(principal, "attendance:schedule:read")
    require_company(principal, company_id)
    statement = select(ScheduleGenerationRun).where(
        ScheduleGenerationRun.company_id == company_id
    )
    if month:
        statement = statement.where(ScheduleGenerationRun.month == month)
    rows = session.scalars(
        statement.order_by(ScheduleGenerationRun.created_at.desc()).limit(limit)
    ).all()
    return [_run_dict(item) for item in rows]


@router.get("/overview")
def overview(
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
    company_id: str = Query(...),
) -> dict:
    require_permission(principal, "attendance:overview:read")
    require_company(principal, company_id)
    roster_count = len(
        session.scalars(
            select(EmployeeSnapshot).where(
                EmployeeSnapshot.company_id == company_id,
                EmployeeSnapshot.status == "ACTIVE",
            )
        ).all()
    )
    employee_count = len(
        session.scalars(
            select(EmployeeSnapshot).where(
                EmployeeSnapshot.company_id == company_id,
                EmployeeSnapshot.status == "ACTIVE",
                EmployeeSnapshot.in_attendance.is_(True),
            )
        ).all()
    )
    rule_count = len(
        session.scalars(
            select(ScheduleRule).where(ScheduleRule.company_id == company_id)
        ).all()
    )
    binding_count = len(
        session.scalars(
            select(RuleBinding).where(
                RuleBinding.company_id == company_id,
                RuleBinding.status == "ACTIVE",
            )
        ).all()
    )
    runs = session.scalars(
        select(ScheduleGenerationRun)
        .where(ScheduleGenerationRun.company_id == company_id)
        .order_by(ScheduleGenerationRun.created_at.desc())
        .limit(1)
    ).all()
    latest_run = _run_dict(runs[0]) if runs else None
    return {
        "company_id": company_id,
        "employee_count": employee_count,
        "roster_count": roster_count,
        "non_attendance_count": max(0, roster_count - employee_count),
        "rule_count": rule_count,
        "binding_count": binding_count,
        "latest_run": latest_run,
        "rolling_horizon_months": 13,
        "feishu_write_enabled": False,
        "feishu_schedule_write_enabled": (
            request.app.state.settings.feishu_schedule_write_enabled
        ),
    }


@router.get("/schedules", response_model=list[DailyScheduleRead])
def list_schedules(
    session: SessionDep,
    principal: PrincipalDep,
    company_id: str = Query(...),
    month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
) -> list[DailySchedule]:
    require_permission(principal, "attendance:schedule:read")
    require_company(principal, company_id)
    days = month_days(month)
    statement = (
        select(DailySchedule)
        .join(
            ScheduleGenerationRun,
            ScheduleGenerationRun.run_id == DailySchedule.run_id,
        )
        .join(
            EmployeeSnapshot,
            and_(
                EmployeeSnapshot.company_id == DailySchedule.company_id,
                EmployeeSnapshot.attendance_employee_id
                == DailySchedule.attendance_employee_id,
                EmployeeSnapshot.in_attendance.is_(True),
            ),
        )
        .where(
            DailySchedule.company_id == company_id,
            DailySchedule.work_date >= days[0],
            DailySchedule.work_date <= days[-1],
            ScheduleGenerationRun.status.in_(
                ["COMPLETED", "COMPLETED_WITH_ANOMALIES"]
            ),
        )
        .order_by(
            DailySchedule.employee_name,
            DailySchedule.work_date,
            ScheduleGenerationRun.created_at.desc(),
        )
    )
    rows = session.scalars(statement).all()
    latest_by_key: dict[tuple[str, date], DailySchedule] = {}
    for row in rows:
        key = (row.attendance_employee_id, row.work_date)
        latest_by_key.setdefault(key, row)
    return list(latest_by_key.values())


def _submission_dict(item: ScheduleSubmission) -> dict:
    return {
        "submission_id": item.submission_id,
        "company_id": item.company_id,
        "month": item.month,
        "run_id": item.run_id,
        "mode": item.mode,
        "status": item.status,
        "employee_count": item.employee_count,
        "schedule_count": item.schedule_count,
        "work_count": item.work_count,
        "rest_count": item.rest_count,
        "operator_user_id": item.operator_user_id,
        "operator_name": item.operator_name,
        "checks": item.checks or [],
        "preview": item.preview or {},
        "errors": item.errors or [],
        "write_result": item.write_result or {},
        "created_by": item.created_by,
        "created_by_name": item.created_by_name,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _audit_timestamp(value: datetime | None) -> float:
    if value is None:
        return 0
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


def _default_feishu_connector(
    session: Session,
    company_id: str,
) -> FeishuConnector:
    connector = session.scalar(
        select(FeishuConnector)
        .where(
            FeishuConnector.company_id == company_id,
            FeishuConnector.status == "ACTIVE",
        )
        .order_by(
            FeishuConnector.is_default.desc(),
            FeishuConnector.created_at,
        )
    )
    if not connector:
        raise ValueError("当前公司未配置可用的飞书机器人")
    return connector


def _feishu_group_members(
    session: Session,
    company_id: str,
    group_ids: set[str],
) -> dict[str, set[str]]:
    connector = _default_feishu_connector(session, company_id)
    service = FeishuSyncService(session, connector)
    members: dict[str, set[str]] = {}
    for group_id in sorted(group_ids):
        members[group_id] = {
            str(item.get("user_id"))
            for item in service.attendance.list_group_users(group_id)
            if item.get("user_id")
        }
    return members


def _live_membership_errors(
    session: Session,
    company_id: str,
    employees: list[EmployeeSnapshot],
    group_names: dict[str, str],
) -> list[dict[str, Any]]:
    membership_errors: list[dict[str, Any]] = []
    try:
        memberships = _feishu_group_members(
            session,
            company_id,
            {
                item.attendance_group_id
                for item in employees
                if item.attendance_group_id
            },
        )
        for employee in employees:
            user_id = employee.attendance_user_id or ""
            group_id = employee.attendance_group_id or ""
            if user_id and user_id in memberships.get(group_id, set()):
                continue
            membership_errors.append(
                {
                    "code": (
                        "ATTENDANCE_USER_ID_MISSING"
                        if not user_id
                        else "EMPLOYEE_NOT_IN_ATTENDANCE_GROUP"
                    ),
                    "message": (
                        "缺少飞书考勤身份，可能不在考勤组"
                        if not user_id
                        else "人员不在目标飞书考勤组"
                    ),
                    "reason": (
                        "本地快照未获取到该人员的飞书考勤 user_id，通常表示"
                        "该人员未加入考勤组、已移出考勤组，或最近一次同步未完成。"
                        "请加入考勤组后重新同步。"
                        if not user_id
                        else (
                            "实时查询飞书考勤组未找到该人员。请先加入考勤组并重新同步，"
                            "否则写入不会生效。"
                        )
                    ),
                    "employee_id": employee.attendance_employee_id,
                    "user_id": user_id or None,
                    "employee_name": employee.employee_name,
                    "group_id": group_id or None,
                    "group_name": group_names.get(
                        group_id,
                        group_id or None,
                    ),
                }
            )
    except Exception as exc:
        membership_errors.append(
            {
                "code": "FEISHU_MEMBERSHIP_CHECK_FAILED",
                "message": "无法实时核验飞书考勤组成员",
                "reason": str(exc),
                "employee_id": None,
                "user_id": None,
                "employee_name": None,
                "group_id": None,
                "group_name": None,
            }
        )
    return membership_errors


@router.post("/schedules/submission-preview", status_code=201)
def preview_schedule_submission(
    payload: ScheduleSubmissionRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:generate")
    require_company(principal, payload.company_id)
    _company(session, payload.company_id)

    employee_statement = select(EmployeeSnapshot).where(
        EmployeeSnapshot.company_id == payload.company_id,
        EmployeeSnapshot.status == "ACTIVE",
        EmployeeSnapshot.in_attendance.is_(True),
    )
    if payload.employee_ids:
        employee_statement = employee_statement.where(
            EmployeeSnapshot.attendance_employee_id.in_(payload.employee_ids)
        )
    employees = session.scalars(
        employee_statement.order_by(EmployeeSnapshot.employee_name)
    ).all()
    employee_ids = {item.attendance_employee_id for item in employees}
    employee_names = {
        item.attendance_employee_id: item.employee_name for item in employees
    }
    group_names = {
        item.attendance_group_id: item.group_name
        for item in session.scalars(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == payload.company_id
            )
        ).all()
    }
    membership_errors = _live_membership_errors(
        session,
        payload.company_id,
        employees,
        group_names,
    )
    run = session.scalar(
        select(ScheduleGenerationRun)
        .where(
            ScheduleGenerationRun.company_id == payload.company_id,
            ScheduleGenerationRun.month == payload.month,
            ScheduleGenerationRun.status.in_(
                ["COMPLETED", "COMPLETED_WITH_ANOMALIES"]
            ),
        )
        .order_by(ScheduleGenerationRun.created_at.desc())
    )
    rows = (
        session.scalars(
            select(DailySchedule).where(
                DailySchedule.run_id == run.run_id,
                DailySchedule.attendance_employee_id.in_(employee_ids),
            )
        ).all()
        if run and employee_ids
        else []
    )
    days = month_days(payload.month)
    rows_by_employee: dict[str, dict[date, DailySchedule]] = defaultdict(dict)
    for row in rows:
        rows_by_employee[row.attendance_employee_id][row.work_date] = row

    missing_employee_ids: list[str] = []
    missing_day_count = 0
    missing_examples: list[dict[str, str]] = []
    for employee in employees:
        expected_days = [
            value
            for value in days
            if (not employee.effective_from or value >= employee.effective_from)
            and (not employee.effective_to or value <= employee.effective_to)
        ]
        employee_rows = rows_by_employee.get(employee.attendance_employee_id, {})
        missing_days = [value for value in expected_days if value not in employee_rows]
        if missing_days:
            missing_employee_ids.append(employee.attendance_employee_id)
            missing_day_count += len(missing_days)
            if len(missing_examples) < 12:
                missing_examples.append(
                    {
                        "employee_id": employee.attendance_employee_id,
                        "employee_name": employee.employee_name,
                        "dates": ",".join(value.isoformat() for value in missing_days[:5]),
                    }
                )

    known_shift_ids = {
        item.shift_id
        for item in session.scalars(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == payload.company_id
            )
        ).all()
    }
    unsupported_rows = [
        row
        for row in rows
        if row.day_state == "WORK" and row.shift_id not in known_shift_ids
    ]
    changed_rules = [
        item.rule_name
        for item in session.scalars(
            select(ScheduleRule).where(
                ScheduleRule.company_id == payload.company_id,
                ScheduleRule.effective_from <= days[-1],
            )
        ).all()
        if run
        and _audit_timestamp(item.updated_at) > _audit_timestamp(run.created_at)
    ]
    draft_adjustments = session.scalars(
        select(ManualScheduleOverride).where(
            ManualScheduleOverride.company_id == payload.company_id,
            ManualScheduleOverride.status == "DRAFT",
            ManualScheduleOverride.date_from <= days[-1],
            ManualScheduleOverride.date_to >= days[0],
        )
    ).all()
    selected_approver = session.scalar(
        select(ScheduleApprover).where(
            ScheduleApprover.company_id == payload.company_id,
            ScheduleApprover.status == "ACTIVE",
            ScheduleApprover.is_selected.is_(True),
        )
    )

    checks = [
        {
            "code": "RUN_AVAILABLE",
            "label": "本地排班结果",
            "status": "PASS" if run else "BLOCK",
            "count": 0 if run else 1,
            "message": f"已找到本地排班结果 {run.run_id}" if run else "尚未生成该月排班",
        },
        {
            "code": "EMPLOYEE_COVERAGE",
            "label": "未生成排班人员",
            "status": "PASS" if not missing_employee_ids else "BLOCK",
            "count": len(missing_employee_ids),
            "message": (
                "所有参与考勤人员均有排班"
                if not missing_employee_ids
                else f"{len(missing_employee_ids)} 人存在缺失日期"
            ),
            "examples": missing_examples,
        },
        {
            "code": "GROUP_MEMBERSHIP",
            "label": "飞书考勤组成员",
            "status": "PASS" if not membership_errors else "BLOCK",
            "count": len(membership_errors),
            "message": (
                "所选人员均在实时飞书考勤组内"
                if not membership_errors
                else f"{len(membership_errors)} 人不在考勤组或缺少考勤 user_id"
            ),
            "examples": membership_errors[:12],
        },
        {
            "code": "DAILY_COVERAGE",
            "label": "人员每天班次或休息状态",
            "status": "PASS" if missing_day_count == 0 else "BLOCK",
            "count": missing_day_count,
            "message": (
                "排班日期完整"
                if missing_day_count == 0
                else f"共缺少 {missing_day_count} 条人员日排班"
            ),
        },
        {
            "code": "SHIFT_SUPPORTED",
            "label": "不支持的班次",
            "status": "PASS" if not unsupported_rows else "BLOCK",
            "count": len(unsupported_rows),
            "message": (
                "班次均可识别"
                if not unsupported_rows
                else f"{len(unsupported_rows)} 条排班引用了未知班次"
            ),
        },
        {
            "code": "RULE_CHANGED",
            "label": "生成后规则变更",
            "status": "PASS" if not changed_rules else "BLOCK",
            "count": len(changed_rules),
            "message": (
                "规则未在生成后修改"
                if not changed_rules
                else "生成后修改过：" + "、".join(changed_rules[:8])
            ),
        },
        {
            "code": "APPROVER_SELECTED",
            "label": "飞书操作人 / 审核人",
            "status": "PASS" if selected_approver else "BLOCK",
            "count": 0 if selected_approver else 1,
            "message": (
                f"已选择 {selected_approver.user_name}"
                if selected_approver
                else "系统配置中尚未选择固定审核人"
            ),
        },
        {
            "code": "UNRESOLVED_CONFLICTS",
            "label": "未处理异常或冲突",
            "status": (
                "PASS"
                if not (run and run.anomaly_count) and not draft_adjustments
                else "BLOCK"
            ),
            "count": (run.anomaly_count if run else 0) + len(draft_adjustments),
            "message": (
                "无未处理异常"
                if not (run and run.anomaly_count) and not draft_adjustments
                else (
                    f"排班异常 {run.anomaly_count if run else 0} 条，"
                    f"待审批人工调整 {len(draft_adjustments)} 条"
                )
            ),
        },
    ]
    has_block = any(item["status"] == "BLOCK" for item in checks)
    work_rows = [row for row in rows if row.day_state == "WORK"]
    rest_rows = [row for row in rows if row.day_state == "REST"]
    add_count = sum(
        row.shift_id in known_shift_ids
        for row in work_rows
        if row.attendance_employee_id in employee_ids
    )
    blocked_schedule_count = missing_day_count + len(unsupported_rows)
    if has_block:
        blocked_schedule_count = max(blocked_schedule_count, add_count)
    preview = {
        "add_count": 0 if has_block else add_count,
        "update_count": 0,
        "skip_count": len(rest_rows),
        "blocked_count": blocked_schedule_count,
        "writer_enabled": False,
        "operator_user_id": (
            selected_approver.user_id if selected_approver else None
        ),
        "operator_name": (
            selected_approver.user_name if selected_approver else None
        ),
    }
    status_value = "BLOCKED" if has_block else "PREVIEW_PASSED"
    submission = ScheduleSubmission(
        submission_id=str(uuid4()),
        company_id=payload.company_id,
        month=payload.month,
        run_id=run.run_id if run else None,
        mode="DRY_RUN",
        status=status_value,
        employee_count=len(employees),
        schedule_count=len(rows),
        work_count=len(work_rows),
        rest_count=len(rest_rows),
        operator_user_id=(
            selected_approver.user_id if selected_approver else None
        ),
        operator_name=(
            selected_approver.user_name if selected_approver else None
        ),
        checks=checks,
        preview=preview,
        errors=membership_errors,
        write_result={},
        created_by=principal.portal_uid,
        created_by_name=principal.display_name,
    )
    session.add(submission)
    _audit(
        session,
        principal,
        company_id=payload.company_id,
        action="schedule.submission.preview",
        object_type="schedule_submission",
        object_id=submission.submission_id,
        detail={
            "month": payload.month,
            "status": status_value,
            "employee_count": len(employees),
            "schedule_count": len(rows),
            "writer_enabled": False,
        },
    )
    session.commit()
    return _submission_dict(submission)


@router.post("/schedules/submission/{submission_id}/submit")
def submit_schedule_submission(
    submission_id: str,
    payload: ScheduleSubmissionRequest,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict:
    require_permission(principal, "attendance:schedule:generate")
    require_company(principal, payload.company_id)
    _company(session, payload.company_id)
    submission = session.get(ScheduleSubmission, submission_id)
    if not submission or submission.company_id != payload.company_id:
        raise HTTPException(status_code=404, detail="submission not found")
    if submission.month != payload.month:
        raise HTTPException(status_code=409, detail="提交记录月份与当前提交月份不一致")
    if submission.status != "PREVIEW_PASSED":
        raise HTTPException(
            status_code=409,
            detail="当前提交记录未通过预演，不能执行飞书写入",
        )
    if not request.app.state.settings.feishu_schedule_write_enabled:
        raise HTTPException(
            status_code=409,
            detail="飞书排班创建接口尚未开放",
        )

    employees_statement = select(EmployeeSnapshot).where(
        EmployeeSnapshot.company_id == payload.company_id,
        EmployeeSnapshot.status == "ACTIVE",
        EmployeeSnapshot.in_attendance.is_(True),
    )
    if payload.employee_ids:
        employees_statement = employees_statement.where(
            EmployeeSnapshot.attendance_employee_id.in_(payload.employee_ids)
        )
    employees = session.scalars(employees_statement).all()
    if not employees:
        raise HTTPException(status_code=400, detail="没有可提交的考勤人员")

    run = session.scalar(
        select(ScheduleGenerationRun)
        .where(
            ScheduleGenerationRun.company_id == payload.company_id,
            ScheduleGenerationRun.month == payload.month,
            ScheduleGenerationRun.status.in_(
                ["COMPLETED", "COMPLETED_WITH_ANOMALIES"]
            ),
        )
        .order_by(ScheduleGenerationRun.created_at.desc())
    )
    if not run:
        raise HTTPException(status_code=409, detail="尚未生成该月排班")
    if run.created_at > submission.created_at:
        raise HTTPException(
            status_code=409,
            detail="预演后已重新生成排班，请重新预演后再提交",
        )

    approver = session.scalar(
        select(ScheduleApprover).where(
            ScheduleApprover.company_id == payload.company_id,
            ScheduleApprover.status == "ACTIVE",
            ScheduleApprover.is_selected.is_(True),
        )
    )
    if not approver:
        raise HTTPException(
            status_code=409,
            detail="系统配置中尚未选择固定审核人",
        )
    connector = _default_feishu_connector(session, payload.company_id)
    group_names = {
        item.attendance_group_id: item.group_name
        for item in session.scalars(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == payload.company_id
            )
        ).all()
    }
    submission.mode = "FEISHU_WRITE"
    submission.status = "SUBMITTING"
    submission.operator_user_id = approver.user_id
    submission.operator_name = approver.user_name

    membership_errors = _live_membership_errors(
        session,
        payload.company_id,
        employees,
        group_names,
    )
    if membership_errors:
        submission.status = "BLOCKED"
        submission.errors = membership_errors
        submission.write_result = {
            "ok": False,
            "blocked_before_write": True,
            "reason": "提交前实时考勤组成员核验未通过",
            "operator_user_id": approver.user_id,
            "operator_name": approver.user_name,
        }
        _audit(
            session,
            principal,
            company_id=payload.company_id,
            action="schedule.submission.blocked",
            object_type="schedule_submission",
            object_id=submission.submission_id,
            detail={
                "month": payload.month,
                "errors": membership_errors,
            },
        )
        session.commit()
        return _submission_dict(submission)

    employee_ids = {item.attendance_employee_id for item in employees}
    rows = session.scalars(
        select(DailySchedule).where(
            DailySchedule.run_id == run.run_id,
            DailySchedule.attendance_employee_id.in_(employee_ids),
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=409, detail="没有可提交的排班明细")

    employees_by_id = {
        item.attendance_employee_id: item for item in employees
    }
    employees_by_user_id = {
        str(item.attendance_user_id): item
        for item in employees
        if item.attendance_user_id
    }
    rows_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    month_number = int(payload.month.replace("-", ""))
    for row in rows:
        employee = employees_by_id.get(row.attendance_employee_id)
        if not employee or not employee.attendance_user_id:
            continue
        rows_by_group[employee.attendance_group_id or ""].append(
            {
                "group_id": employee.attendance_group_id,
                "shift_id": row.shift_id if row.day_state == "WORK" else "0",
                "month": month_number,
                "user_id": employee.attendance_user_id,
                "day_no": row.work_date.day,
            }
        )

    service = FeishuSyncService(session, connector)
    errors: list[dict[str, Any]] = []
    batches: list[dict[str, Any]] = []
    successful_rows = 0
    attempted_rows = 0
    stopped = False
    for group_id, group_rows in sorted(rows_by_group.items()):
        for offset in range(0, len(group_rows), 50):
            batch = group_rows[offset : offset + 50]
            attempted_rows += len(batch)
            try:
                result = service.attendance.add_schedule(
                    group_id=group_id,
                    daily_shifts=batch,
                    operator_id=approver.user_id,
                )
                successful_rows += len(batch)
                batches.append(
                    {
                        "group_id": group_id,
                        "group_name": group_names.get(group_id, group_id),
                        "row_count": len(batch),
                        "status": "SUBMITTED",
                        "response": result,
                    }
                )
            except Exception as exc:
                batch_errors, raw_result = explain_schedule_write_error(
                    exc,
                    employees_by_user_id=employees_by_user_id,
                    group_names=group_names,
                )
                errors.extend(batch_errors)
                batches.append(
                    {
                        "group_id": group_id,
                        "group_name": group_names.get(group_id, group_id),
                        "row_count": len(batch),
                        "status": "FAILED",
                        "response": raw_result,
                    }
                )
                stopped = True
                break
        if stopped:
            break

    submission.write_result = {
        "ok": not errors,
        "operator_user_id": approver.user_id,
        "operator_name": approver.user_name,
        "batch_size": 50,
        "attempted_rows": attempted_rows,
        "successful_rows": successful_rows,
        "total_rows": sum(len(items) for items in rows_by_group.values()),
        "batches": batches,
    }
    if errors:
        submission.status = (
            "PARTIAL_FAILED" if successful_rows else "FAILED"
        )
        submission.errors = errors
        action = "schedule.submission.failed"
    else:
        submission.status = "SUBMITTED"
        submission.errors = []
        action = "schedule.submission.submitted"
    _audit(
        session,
        principal,
        company_id=payload.company_id,
        action=action,
        object_type="schedule_submission",
        object_id=submission.submission_id,
        detail={
            "month": payload.month,
            "status": submission.status,
            "operator_user_id": approver.user_id,
            "successful_rows": successful_rows,
            "errors": errors,
        },
    )
    session.commit()
    return _submission_dict(submission)


@router.get("/schedules/submissions")
def list_schedule_submissions(
    session: SessionDep,
    principal: PrincipalDep,
    company_id: str = Query(...),
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    status_value: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=300),
) -> list[dict]:
    require_permission(principal, "attendance:schedule:read")
    require_company(principal, company_id)
    statement = select(ScheduleSubmission).where(
        ScheduleSubmission.company_id == company_id
    )
    if month:
        statement = statement.where(ScheduleSubmission.month == month)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="开始日期不能晚于结束日期",
        )
    if date_from:
        statement = statement.where(
            ScheduleSubmission.created_at
            >= datetime.combine(
                date_from,
                time.min,
                tzinfo=SHANGHAI_TIMEZONE,
            )
        )
    if date_to:
        statement = statement.where(
            ScheduleSubmission.created_at
            < datetime.combine(
                date_to + timedelta(days=1),
                time.min,
                tzinfo=SHANGHAI_TIMEZONE,
            )
        )
    if status_value:
        statement = statement.where(ScheduleSubmission.status == status_value)
    rows = session.scalars(
        statement.order_by(ScheduleSubmission.created_at.desc()).limit(limit)
    ).all()
    return [_submission_dict(item) for item in rows]


def _month_sequence(start_month: str, end_month: str) -> list[str]:
    start_year, start_number = map(int, start_month.split("-"))
    end_year, end_number = map(int, end_month.split("-"))
    current = start_year * 12 + start_number - 1
    end = end_year * 12 + end_number - 1
    if end < current:
        raise HTTPException(status_code=400, detail="end_month must be after start_month")
    if end - current > 23:
        raise HTTPException(status_code=400, detail="export range cannot exceed 24 months")
    values: list[str] = []
    while current <= end:
        year, month_number = divmod(current, 12)
        values.append(f"{year:04d}-{month_number + 1:02d}")
        current += 1
    return values


@router.post("/schedules/export")
def export_schedules(
    payload: ScheduleExportRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> FileResponse:
    require_permission(principal, "attendance:schedule:export")
    require_company(principal, payload.company_id)
    company = _company(session, payload.company_id)
    if payload.export_type == "FEISHU_GENERAL" and payload.format != "xlsx":
        raise HTTPException(
            status_code=400,
            detail="飞书通用格式仅支持 XLSX",
        )
    months = (
        sorted(payload.months)
        if payload.months
        else _month_sequence(payload.start_month or "", payload.end_month or "")
    )
    if len(months) > 24:
        raise HTTPException(status_code=400, detail="export cannot exceed 24 months")
    month_set = set(months)
    first_days = month_days(months[0])
    last_days = month_days(months[-1])
    statement = (
        select(DailySchedule)
        .join(
            ScheduleGenerationRun,
            ScheduleGenerationRun.run_id == DailySchedule.run_id,
        )
        .join(
            EmployeeSnapshot,
            and_(
                EmployeeSnapshot.company_id == DailySchedule.company_id,
                EmployeeSnapshot.attendance_employee_id
                == DailySchedule.attendance_employee_id,
                EmployeeSnapshot.in_attendance.is_(True),
            ),
        )
        .where(
            DailySchedule.company_id == payload.company_id,
            DailySchedule.work_date >= first_days[0],
            DailySchedule.work_date <= last_days[-1],
            ScheduleGenerationRun.status.in_(
                ["COMPLETED", "COMPLETED_WITH_ANOMALIES"]
            ),
        )
        .order_by(
            DailySchedule.work_date,
            DailySchedule.employee_name,
            ScheduleGenerationRun.created_at.desc(),
        )
    )
    if payload.employee_ids:
        statement = statement.where(
            DailySchedule.attendance_employee_id.in_(payload.employee_ids)
        )
    include_rest = (
        True
        if payload.export_type == "FEISHU_GENERAL"
        else payload.include_rest
    )
    if not include_rest:
        statement = statement.where(DailySchedule.day_state == "WORK")
    rows = session.scalars(statement).all()
    latest: dict[tuple[str, date], DailySchedule] = {}
    for row in rows:
        if row.work_date.isoformat()[:7] not in month_set:
            continue
        latest.setdefault((row.attendance_employee_id, row.work_date), row)

    if payload.export_type == "FEISHU_GENERAL":
        employee_ids = {
            item.attendance_employee_id for item in latest.values()
        }
        employees = (
            session.scalars(
                select(EmployeeSnapshot).where(
                    EmployeeSnapshot.company_id == payload.company_id,
                    EmployeeSnapshot.attendance_employee_id.in_(employee_ids),
                )
            ).all()
            if employee_ids
            else []
        )
        shifts = session.scalars(
            select(ShiftSnapshot).where(
                ShiftSnapshot.company_id == payload.company_id
            )
        ).all()
        content = build_feishu_general_workbook(
            months=months,
            company_name=company.company_name,
            employees=list(employees),
            schedules=list(latest.values()),
            shifts=list(shifts),
        )
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        suffix = "xlsx"
    elif payload.format == "csv":
        import csv
        import io

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["日期", "人员ID", "姓名", "部门ID", "考勤组", "规则分组", "规则", "状态", "班次ID"]
        )
        for item in sorted(
            latest.values(),
            key=lambda row: (row.work_date, row.employee_name),
        ):
            writer.writerow(
                [
                    item.work_date.isoformat(),
                    item.attendance_employee_id,
                    item.employee_name,
                    item.department_id or "",
                    item.attendance_group_id,
                    item.personnel_group_code,
                    item.rule_id,
                    item.day_state,
                    item.shift_id,
                ]
            )
        content = ("\ufeff" + buffer.getvalue()).encode("utf-8")
        media_type = "text/csv; charset=utf-8"
        suffix = "csv"
    else:
        workbook = Workbook()
        workbook.remove(workbook.active)
        for month in months:
            sheet = workbook.create_sheet(month)
            sheet.append(
                ["日期", "人员ID", "姓名", "部门ID", "考勤组", "规则分组", "规则", "状态", "班次ID"]
            )
            month_rows = [
                item
                for item in latest.values()
                if item.work_date.isoformat().startswith(month)
            ]
            for item in sorted(
                month_rows,
                key=lambda row: (row.work_date, row.employee_name),
            ):
                sheet.append(
                    [
                        item.work_date.isoformat(),
                        item.attendance_employee_id,
                        item.employee_name,
                        item.department_id or "",
                        item.attendance_group_id,
                        item.personnel_group_code,
                        item.rule_id,
                        item.day_state,
                        item.shift_id,
                    ]
                )
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            widths = [12, 20, 14, 20, 20, 20, 28, 12, 24]
            for index, width in enumerate(widths, start=1):
                sheet.column_dimensions[
                    chr(64 + index)
                ].width = width
        buffer = BytesIO()
        workbook.save(buffer)
        content = buffer.getvalue()
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        suffix = "xlsx"

    if payload.export_type == "FEISHU_GENERAL":
        display_filename = (
            f"{payload.company_id}-飞书通用-"
            f"{months[0]}_to_{months[-1]}.{suffix}"
        )
        ascii_filename = (
            f"{payload.company_id}-feishu-general-"
            f"{months[0]}_to_{months[-1]}.{suffix}"
        )
    else:
        display_filename = (
            f"{payload.company_id}-系统内部-"
            f"{months[0]}_to_{months[-1]}.{suffix}"
        )
        ascii_filename = (
            f"{payload.company_id}-system-internal-"
            f"{months[0]}_to_{months[-1]}.{suffix}"
        )
    _audit(
        session,
        principal,
        company_id=payload.company_id,
        action="schedule.export",
        object_type="schedule_export",
        object_id=display_filename,
        detail={
            "months": months,
            "employee_count": len(payload.employee_ids) or "ALL",
            "include_rest": include_rest,
            "export_type": payload.export_type,
            "format": payload.format,
            "records": len(latest),
        },
    )
    session.commit()
    return FileResponse(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_filename}"; '
                f"filename*=UTF-8''{quote(display_filename)}"
            ),
        },
    )
