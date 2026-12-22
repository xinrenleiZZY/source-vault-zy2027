from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select

from .auth import Principal
from .db import Database
from .models import (
    AuditEvent,
    EmployeeSnapshot,
    ScheduleGenerationRun,
    ScheduleTask,
    ScheduleTaskItem,
    utc_now,
)
from .schemas import ScheduleGenerateRequest


def month_sequence(start: str, end: str) -> list[str]:
    start_index = int(start[:4]) * 12 + int(start[5:]) - 1
    end_index = int(end[:4]) * 12 + int(end[5:]) - 1
    return [
        f"{(serial // 12):04d}-{(serial % 12) + 1:02d}"
        for serial in range(start_index, end_index + 1)
    ]


def _task_principal(task: ScheduleTask) -> Principal:
    return Principal(
        portal_uid=task.created_by,
        portal_tenant_id="0",
        display_name=task.created_by_name or task.created_by,
        permissions=frozenset({"*"}),
        allowed_company_ids=frozenset(task.company_ids),
        allowed_department_ids=frozenset({"*"}),
        include_self=True,
        request_id=f"schedule-task:{task.task_id}",
    )


def _scope_employee_ids(
    session,
    task: ScheduleTask,
    company_id: str,
) -> list[str]:
    if task.scope_type == "ALL":
        return []
    statement = select(EmployeeSnapshot.attendance_employee_id).where(
        EmployeeSnapshot.company_id == company_id,
        EmployeeSnapshot.status == "ACTIVE",
        EmployeeSnapshot.in_attendance.is_(True),
    )
    if task.scope_type == "GROUP":
        statement = statement.where(
            EmployeeSnapshot.attendance_group_id.in_(
                task.attendance_group_ids or [""]
            )
        )
    elif task.scope_type == "EMPLOYEE":
        statement = statement.where(
            EmployeeSnapshot.attendance_employee_id.in_(
                task.employee_ids or [""]
            )
        )
    return list(session.scalars(statement).all())


def _refresh_task_totals(session, task: ScheduleTask) -> None:
    items = session.scalars(
        select(ScheduleTaskItem).where(ScheduleTaskItem.task_id == task.task_id)
    ).all()
    task.completed_items = sum(item.status == "COMPLETED" for item in items)
    task.skipped_items = sum(item.status == "SKIPPED" for item in items)
    task.failed_items = sum(item.status == "FAILED" for item in items)
    task.total_employees = sum(item.employee_count for item in items)
    task.total_schedules = sum(item.schedule_count for item in items)
    task.total_anomalies = sum(item.anomaly_count for item in items)
    task.updated_at = utc_now()
    if task.cancel_requested:
        task.status = "CANCELLED"
    elif task.failed_items and not task.completed_items and not task.skipped_items:
        task.status = "FAILED"
    elif task.failed_items:
        task.status = "PARTIAL_FAILED"
    else:
        task.status = "COMPLETED"


def _write_task_audit(
    session,
    task: ScheduleTask,
    action: str,
) -> None:
    for company_id in task.company_ids:
        session.add(
            AuditEvent(
                audit_id=str(uuid4()),
                company_id=company_id,
                portal_tenant_id="0",
                portal_uid=task.created_by,
                operator_name=task.created_by_name,
                action=action,
                event_kind="BUSINESS",
                object_type="schedule_task",
                object_id=task.task_id,
                detail={
                    "status": task.status,
                    "month_from": task.month_from,
                    "month_to": task.month_to,
                    "scope_type": task.scope_type,
                    "generation_mode": task.generation_mode,
                    "completed_items": task.completed_items,
                    "failed_items": task.failed_items,
                    "skipped_items": task.skipped_items,
                    "total_schedules": task.total_schedules,
                    "total_anomalies": task.total_anomalies,
                },
            )
        )


def run_schedule_task(database: Database, task_id: str) -> None:
    from .api import generate_schedules

    with database.session_factory() as session:
        task = session.get(ScheduleTask, task_id)
        if not task or task.status in {"COMPLETED", "PARTIAL_FAILED", "FAILED", "CANCELLED"}:
            return
        task.status = "RUNNING"
        task.started_at = task.started_at or utc_now()
        task.updated_at = utc_now()
        session.commit()
        principal = _task_principal(task)
        items = session.scalars(
            select(ScheduleTaskItem)
            .where(ScheduleTaskItem.task_id == task.task_id)
            .order_by(
                ScheduleTaskItem.company_id,
                ScheduleTaskItem.month,
            )
        ).all()

        for item in items:
            session.refresh(task)
            if task.cancel_requested:
                if item.status == "QUEUED":
                    item.status = "CANCELLED"
                continue
            if item.status != "QUEUED":
                continue
            item.status = "RUNNING"
            item.started_at = utc_now()
            session.commit()
            try:
                if task.generation_mode == "FILL_MISSING":
                    existing = session.scalar(
                        select(ScheduleGenerationRun)
                        .where(
                            ScheduleGenerationRun.company_id == item.company_id,
                            ScheduleGenerationRun.month == item.month,
                            ScheduleGenerationRun.status.in_(
                                ["COMPLETED", "COMPLETED_WITH_ANOMALIES"]
                            ),
                        )
                        .order_by(ScheduleGenerationRun.created_at.desc())
                    )
                    if existing:
                        item.status = "SKIPPED"
                        item.run_id = existing.run_id
                        item.employee_count = existing.employee_count
                        item.schedule_count = existing.schedule_count
                        item.anomaly_count = existing.anomaly_count
                        item.skipped_reason = "该月份已有排班，按补齐缺失模式跳过"
                        item.finished_at = utc_now()
                        session.commit()
                        continue

                employee_ids = _scope_employee_ids(
                    session,
                    task,
                    item.company_id,
                )
                if task.scope_type != "ALL" and not employee_ids:
                    item.status = "SKIPPED"
                    item.skipped_reason = "所选范围内没有参与考勤人员"
                    item.finished_at = utc_now()
                    session.commit()
                    continue
                result = generate_schedules(
                    ScheduleGenerateRequest(
                        company_id=item.company_id,
                        month=item.month,
                        employee_ids=employee_ids,
                    ),
                    session,
                    principal,
                )
                item.status = "COMPLETED"
                item.run_id = result["run_id"]
                item.employee_count = result["employee_count"]
                item.schedule_count = result["schedule_count"]
                item.anomaly_count = result["anomaly_count"]
                item.error_message = None
                item.finished_at = utc_now()
            except Exception as exc:
                session.rollback()
                item = session.get(ScheduleTaskItem, item.id)
                task = session.get(ScheduleTask, task.task_id)
                if item:
                    item.status = "FAILED"
                    item.error_message = str(exc)[:2000]
                    item.finished_at = utc_now()
            session.commit()

        task = session.get(ScheduleTask, task.task_id)
        if task:
            _refresh_task_totals(session, task)
            task.finished_at = utc_now()
            _write_task_audit(session, task, "schedule.task.completed")
            session.commit()
