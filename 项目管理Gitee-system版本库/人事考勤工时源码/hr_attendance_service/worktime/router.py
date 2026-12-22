from __future__ import annotations

import os
from datetime import date
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from feishu_api.app_registry import FeishuApp
from feishu_api.client import FeishuClient

from ..auth import Principal, get_principal, require_company, require_permission
from ..models import AttendanceCompany, FeishuConnector
from .export import build_summary_workbook
from .models import PeriodWindow
from .service import WorktimeService
from .source import FeishuWorktimeSource

router = APIRouter(prefix="/api/hr-attendance/worktime")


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
        FeishuConnector.status == "ACTIVE",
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


def _service(company: AttendanceCompany, connector: FeishuConnector) -> WorktimeService:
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
    service = _service(company, connector)
    try:
        return service.preview(
            period=PeriodWindow(payload.start_date, payload.end_date),
            group_ids=payload.group_ids,
            operator_employee_id=payload.operator_employee_id,
            approval_codes=payload.approval_codes,
            collect_approvals=payload.collect_approvals,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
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
        "attendance:worktime:view",
    )
    return report.to_json_dict()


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
