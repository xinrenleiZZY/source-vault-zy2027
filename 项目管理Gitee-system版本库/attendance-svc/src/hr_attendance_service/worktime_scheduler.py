from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from feishu_api.app_registry import FeishuApp
from feishu_api.client import FeishuClient

from .connector_secrets import load_connector_secrets
from .db import Database
from .models import AttendanceCompany, AuditEvent, FeishuConnector
from .worktime.db_models import (
    WorktimeCalculationRun,
    WorktimePersonResult,
    WorktimeSchedulerRun,
)
from .worktime.models import PeriodWindow
from .worktime.service import WorktimeService
from .worktime.source import FeishuWorktimeSource

SHANGHAI = ZoneInfo("Asia/Shanghai")
DAILY_TASK = "DAILY_CURRENT_MONTH"
MONTHLY_TASK = "MONTHLY_PREVIOUS_MONTH"
SCHEDULE_TIME = time(9, 30)


class WorktimeRunAlreadyRunningError(RuntimeError):
    pass


def _month_bounds(value: date) -> tuple[date, date]:
    first = value.replace(day=1)
    next_month = (
        date(first.year + 1, 1, 1)
        if first.month == 12
        else date(first.year, first.month + 1, 1)
    )
    return first, date.fromordinal(next_month.toordinal() - 1)


def _previous_month(value: date) -> date:
    first = value.replace(day=1)
    return first - timedelta(days=1)


def task_period(task_type: str, today: date) -> tuple[date, date]:
    if task_type == DAILY_TASK:
        return _month_bounds(today)
    if task_type == MONTHLY_TASK:
        return _month_bounds(_previous_month(today))
    raise ValueError(f"unsupported worktime scheduler task: {task_type}")


def due_tasks(now: datetime | None = None) -> list[tuple[str, datetime, date, date]]:
    current = (now or datetime.now(timezone.utc)).astimezone(SHANGHAI)
    scheduled = datetime.combine(current.date(), SCHEDULE_TIME, SHANGHAI)
    if not (scheduled <= current < scheduled + timedelta(minutes=15)):
        return []
    result = []
    for task_type in (DAILY_TASK, MONTHLY_TASK):
        if task_type == MONTHLY_TASK and current.day != 1:
            continue
        start, end = task_period(task_type, current.date())
        result.append((task_type, scheduled, start, end))
    return result


def schedule_key(task_type: str, scheduled: datetime) -> str:
    return f"{task_type}:{scheduled.astimezone(SHANGHAI):%Y%m%d}"


def _summary_map(report) -> dict[str, dict[str, Any]]:
    return {
        item["employee_id"]: item
        for item in report.to_json_dict()["summaries"]
    }


def previous_people_map(
    session,
    *,
    company_id: str,
    period_start: date,
    period_end: date,
) -> dict[str, dict[str, Any]]:
    previous_run = session.scalar(
        select(WorktimeCalculationRun)
        .where(
            WorktimeCalculationRun.company_id == company_id,
            WorktimeCalculationRun.period_start == period_start,
            WorktimeCalculationRun.period_end == period_end,
            WorktimeCalculationRun.status.in_(("COMPLETED", "PARTIAL")),
        )
        .order_by(WorktimeCalculationRun.created_at.desc())
        .limit(1)
    )
    if not previous_run:
        return {}
    return {
        row.employee_id: row.metrics
        for row in session.scalars(
            select(WorktimePersonResult).where(
                WorktimePersonResult.run_id == previous_run.run_id
            )
        ).all()
    }


def begin_manual_worktime_run(
    session,
    *,
    company_id: str,
    company_name: str,
    period_start: date,
    period_end: date,
    operator_uid: str,
    operator_name: str,
) -> WorktimeSchedulerRun:
    existing = session.scalar(
        select(WorktimeSchedulerRun).where(
            WorktimeSchedulerRun.company_id == company_id,
            WorktimeSchedulerRun.period_start == period_start,
            WorktimeSchedulerRun.period_end == period_end,
            WorktimeSchedulerRun.trigger_type == "MANUAL",
            WorktimeSchedulerRun.status == "RUNNING",
        )
    )
    if existing:
        raise WorktimeRunAlreadyRunningError(
            "this company and period is already being calculated"
        )
    now = datetime.now(timezone.utc)
    run = WorktimeSchedulerRun(
        id=str(uuid4()),
        task_type="MANUAL",
        trigger_type="MANUAL",
        company_id=company_id,
        schedule_key=(
            f"MANUAL:{company_id}:{period_start:%Y%m%d}-{period_end:%Y%m%d}:"
            f"{uuid4().hex}"
        ),
        scheduled_for=now,
        period_start=period_start,
        period_end=period_end,
        status="RUNNING",
        company_count=1,
        details=[{"company_id": company_id, "company_name": company_name}],
        started_at=now,
        created_by=operator_uid,
        operator_uid=operator_uid,
        operator_name=operator_name,
    )
    session.add(run)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise WorktimeRunAlreadyRunningError(
            "this company and period is already being calculated"
        ) from exc
    return run


def finish_manual_worktime_run(
    session,
    *,
    run_id: str,
    company_name: str,
    report=None,
    previous: dict[str, dict[str, Any]] | None = None,
    error: str | None = None,
) -> WorktimeSchedulerRun | None:
    run = session.get(WorktimeSchedulerRun, run_id)
    if not run:
        return None
    run.finished_at = datetime.now(timezone.utc)
    if error or report is None:
        run.status = "FAILED"
        run.error = (error or "manual calculation failed")[:2000]
        run.details = [
            {
                "company_id": run.company_id,
                "company_name": company_name,
                "status": "FAILED",
                "error": run.error,
            }
        ]
        session.commit()
        return run
    current = _summary_map(report)
    previous = previous or {}
    added = len(set(current) - set(previous))
    removed = len(set(previous) - set(current))
    changed = sum(
        1
        for employee_id in set(current) & set(previous)
        if current[employee_id] != previous[employee_id]
    )
    run.status = "PARTIAL" if report.warnings else "SUCCESS"
    run.error = None
    run.previous_people = len(previous)
    run.current_people = len(current)
    run.added_people = added
    run.removed_people = removed
    run.changed_people = changed
    run.details = [
        {
            "company_id": run.company_id,
            "company_name": company_name,
            "status": run.status,
            "run_id": report.run_id,
            "previous_people": len(previous),
            "current_people": len(current),
            "added_people": added,
            "removed_people": removed,
            "changed_people": changed,
            "warnings": list(report.warnings),
        }
    ]
    session.commit()
    return run


def run_scheduled_worktime(
    database: Database,
    *,
    task_type: str,
    scheduled_for: datetime,
    period_start: date,
    period_end: date,
) -> dict[str, Any]:
    key = schedule_key(task_type, scheduled_for)
    with database.session_factory() as session:
        existing = session.scalar(
            select(WorktimeSchedulerRun).where(
                WorktimeSchedulerRun.schedule_key == key
            )
        )
        if existing:
            return _run_dict(existing)
        run_log = WorktimeSchedulerRun(
            id=str(uuid4()),
            task_type=task_type,
            trigger_type="SCHEDULED",
            schedule_key=key,
            scheduled_for=scheduled_for,
            period_start=period_start,
            period_end=period_end,
            status="RUNNING",
            started_at=datetime.now(timezone.utc),
            created_by="worktime-scheduler",
            operator_uid="worktime-scheduler",
            operator_name="系统定时任务",
        )
        session.add(run_log)
        try:
            session.commit()
        except Exception:
            session.rollback()
            existing = session.scalar(
                select(WorktimeSchedulerRun).where(
                    WorktimeSchedulerRun.schedule_key == key
                )
            )
            if existing:
                return _run_dict(existing)
            raise

        companies = list(
            session.scalars(
                select(AttendanceCompany)
                .where(AttendanceCompany.status == "ACTIVE")
                .order_by(AttendanceCompany.company_name)
            ).all()
        )
        details: list[dict[str, Any]] = []
        for company in companies:
            connector = session.scalar(
                select(FeishuConnector)
                .where(
                    FeishuConnector.company_id == company.company_id,
                    FeishuConnector.status.in_(("ACTIVE", "ERROR")),
                )
                .order_by(
                    FeishuConnector.is_default.desc(),
                    FeishuConnector.created_at,
                )
            )
            if not connector:
                details.append(
                    {
                        "company_id": company.company_id,
                        "company_name": company.company_name,
                        "status": "SKIPPED",
                        "error": "没有可用飞书机器人",
                    }
                )
                continue
            try:
                load_connector_secrets()
                app = FeishuApp(
                    app_key=connector.connector_id,
                    name=connector.connector_name,
                    app_id=connector.app_id,
                    secret_env=connector.secret_env,
                    status="ACTIVE",
                    capabilities=connector.capabilities or ["attendance"],
                )
                source = FeishuWorktimeSource(FeishuClient(app))
                previous_run = session.scalar(
                    select(WorktimeCalculationRun)
                    .where(
                        WorktimeCalculationRun.company_id == company.company_id,
                        WorktimeCalculationRun.period_start == period_start,
                        WorktimeCalculationRun.period_end == period_end,
                        WorktimeCalculationRun.status.in_(
                            ("COMPLETED", "PARTIAL")
                        ),
                    )
                    .order_by(WorktimeCalculationRun.created_at.desc())
                    .limit(1)
                )
                previous = (
                    {
                        row.employee_id: row.metrics
                        for row in session.scalars(
                            select(WorktimePersonResult).where(
                                WorktimePersonResult.run_id
                                == previous_run.run_id
                            )
                        ).all()
                    }
                    if previous_run
                    else {}
                )
                service = WorktimeService(
                    source=source,
                    company_id=company.company_id,
                    company_name=company.company_name,
                    timezone_name=company.timezone,
                    session=session,
                    persist=True,
                    created_by="worktime-scheduler",
                )
                report = service.preview(
                    period=PeriodWindow(period_start, period_end),
                    collect_approvals=True,
                )
                current = _summary_map(report)
                added = len(set(current) - set(previous))
                removed = len(set(previous) - set(current))
                changed = sum(
                    1
                    for employee_id in set(current) & set(previous)
                    if current[employee_id] != previous[employee_id]
                )
                details.append(
                    {
                        "company_id": company.company_id,
                        "company_name": company.company_name,
                        "status": report.to_json_dict()["persistence"][
                            "persisted"
                        ]
                        and ("PARTIAL" if report.warnings else "SUCCESS"),
                        "run_id": report.run_id,
                        "previous_people": len(previous),
                        "current_people": len(current),
                        "added_people": added,
                        "removed_people": removed,
                        "changed_people": changed,
                        "warnings": list(report.warnings),
                    }
                )
            except Exception as exc:
                session.rollback()
                details.append(
                    {
                        "company_id": company.company_id,
                        "company_name": company.company_name,
                        "status": "FAILED",
                        "error": str(exc)[:1000],
                    }
                )

        run_log = session.get(WorktimeSchedulerRun, run_log.id)
        if run_log:
            executable = [item for item in details if item["status"] != "SKIPPED"]
            failures = [item for item in details if item["status"] == "FAILED"]
            run_log.company_count = len(details)
            run_log.previous_people = sum(
                int(item.get("previous_people", 0)) for item in details
            )
            run_log.current_people = sum(
                int(item.get("current_people", 0)) for item in details
            )
            run_log.added_people = sum(
                int(item.get("added_people", 0)) for item in details
            )
            run_log.removed_people = sum(
                int(item.get("removed_people", 0)) for item in details
            )
            run_log.changed_people = sum(
                int(item.get("changed_people", 0)) for item in details
            )
            run_log.details = details
            run_log.status = (
                "FAILED"
                if executable and len(failures) == len(executable)
                else "PARTIAL"
                if failures or any(
                    item["status"] == "PARTIAL" for item in details
                )
                else "SUCCESS"
            )
            run_log.finished_at = datetime.now(timezone.utc)
            session.add(
                AuditEvent(
                    audit_id=str(uuid4()),
                    company_id="GLOBAL",
                    portal_tenant_id="0",
                    portal_uid="worktime-scheduler",
                    operator_name="工时定时任务",
                    action="worktime.scheduler.complete",
                    event_kind="BUSINESS",
                    object_type="worktime_scheduler_run",
                    object_id=run_log.id,
                    detail={
                        "task_type": task_type,
                        "period_start": period_start.isoformat(),
                        "period_end": period_end.isoformat(),
                        "status": run_log.status,
                        "company_count": run_log.company_count,
                        "previous_people": run_log.previous_people,
                        "current_people": run_log.current_people,
                        "added_people": run_log.added_people,
                        "removed_people": run_log.removed_people,
                        "changed_people": run_log.changed_people,
                    },
                )
            )
            session.commit()
            return _run_dict(run_log)
        return {
            "id": run_log.id if run_log else None,
            "status": "FAILED",
            "details": details,
        }


def _run_dict(run: WorktimeSchedulerRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "task_type": run.task_type,
        "trigger_type": run.trigger_type,
        "company_id": run.company_id,
        "schedule_key": run.schedule_key,
        "scheduled_for": run.scheduled_for,
        "period_start": run.period_start,
        "period_end": run.period_end,
        "status": run.status,
        "company_count": run.company_count,
        "previous_people": run.previous_people,
        "current_people": run.current_people,
        "added_people": run.added_people,
        "removed_people": run.removed_people,
        "changed_people": run.changed_people,
        "details": run.details or [],
        "error": run.error,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "operator_uid": run.operator_uid,
        "operator_name": run.operator_name,
    }


def scheduler_catalog(now: datetime | None = None) -> list[dict[str, Any]]:
    current = (now or datetime.now(timezone.utc)).astimezone(SHANGHAI)
    daily_date = current.date()
    daily_at = datetime.combine(daily_date, SCHEDULE_TIME, SHANGHAI)
    if daily_at <= current:
        daily_at += timedelta(days=1)
    if current.day == 1:
        month_at = datetime.combine(current.date(), SCHEDULE_TIME, SHANGHAI)
        if month_at <= current:
            month_at = datetime.combine(
                date(current.year + 1, 1, 1)
                if current.month == 12
                else date(current.year, current.month + 1, 1),
                SCHEDULE_TIME,
                SHANGHAI,
            )
    else:
        next_first = date(current.year + 1, 1, 1) if current.month == 12 else date(
            current.year, current.month + 1, 1
        )
        month_at = datetime.combine(next_first, SCHEDULE_TIME, SHANGHAI)
    return [
        {
            "task_type": DAILY_TASK,
            "name": "每日计算本月",
            "schedule": "每天 09:30",
            "next_run_at": daily_at.isoformat(),
        },
        {
            "task_type": MONTHLY_TASK,
            "name": "月初计算上月",
            "schedule": "每月 1 日 09:30",
            "next_run_at": month_at.isoformat(),
        },
    ]


async def worktime_scheduler_loop(database: Database) -> None:
    await asyncio.sleep(15)
    while True:
        try:
            for task_type, scheduled, start, end in due_tasks():
                await asyncio.to_thread(
                    run_scheduled_worktime,
                    database,
                    task_type=task_type,
                    scheduled_for=scheduled,
                    period_start=start,
                    period_end=end,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            # The next iteration retries because no completed schedule key was written.
            pass
        await asyncio.sleep(30)
