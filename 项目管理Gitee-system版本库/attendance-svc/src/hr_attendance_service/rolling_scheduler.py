from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .api import generate_schedules
from .auth import Principal
from .db import Database
from .models import AttendanceCompany, EmployeeSnapshot, ScheduleGenerationRun
from .schemas import ScheduleGenerateRequest


logger = logging.getLogger(__name__)
TIMEZONE = ZoneInfo("Asia/Shanghai")
ROLLING_MONTHS = 13


def _month_sequence(start: datetime, count: int) -> list[str]:
    start_index = start.year * 12 + start.month - 1
    values: list[str] = []
    for offset in range(count):
        year, month = divmod(start_index + offset, 12)
        values.append(f"{year:04d}-{month + 1:02d}")
    return values


def _system_principal() -> Principal:
    return Principal(
        portal_uid="system-scheduler",
        portal_tenant_id="0",
        display_name="滚动排班调度器",
        permissions=frozenset({"*"}),
        allowed_company_ids=frozenset({"*"}),
        allowed_department_ids=frozenset({"*"}),
        include_self=False,
        request_id="rolling-scheduler",
    )


def run_rolling_schedule(database: Database) -> dict[str, int]:
    generated = 0
    skipped = 0
    failed = 0
    months = _month_sequence(datetime.now(TIMEZONE), ROLLING_MONTHS)
    with database.session_factory() as session:
        companies = session.scalars(
            select(AttendanceCompany)
            .where(AttendanceCompany.status == "ACTIVE")
            .order_by(AttendanceCompany.company_id)
        ).all()
        for company in companies:
            employee_exists = session.scalar(
                select(EmployeeSnapshot.id)
                .where(
                    EmployeeSnapshot.company_id == company.company_id,
                    EmployeeSnapshot.status == "ACTIVE",
                    EmployeeSnapshot.in_attendance.is_(True),
                )
                .limit(1)
            )
            if employee_exists is None:
                continue
            for month in months:
                completed = session.scalar(
                    select(ScheduleGenerationRun.run_id)
                    .where(
                        ScheduleGenerationRun.company_id == company.company_id,
                        ScheduleGenerationRun.month == month,
                        ScheduleGenerationRun.status.in_(
                            ["COMPLETED", "COMPLETED_WITH_ANOMALIES"]
                        ),
                    )
                    .limit(1)
                )
                if completed is not None:
                    skipped += 1
                    continue
                try:
                    generate_schedules(
                        ScheduleGenerateRequest(
                            company_id=company.company_id,
                            month=month,
                        ),
                        session,
                        _system_principal(),
                    )
                    generated += 1
                except Exception:
                    session.rollback()
                    failed += 1
                    logger.exception(
                        "rolling schedule generation failed: company=%s month=%s",
                        company.company_id,
                        month,
                    )
    logger.info(
        "rolling schedule finished: generated=%s skipped=%s failed=%s",
        generated,
        skipped,
        failed,
    )
    return {"generated": generated, "skipped": skipped, "failed": failed}


def _next_three_am_delay() -> float:
    now = datetime.now(TIMEZONE)
    target = datetime.combine(now.date(), time(hour=3), tzinfo=TIMEZONE)
    if target <= now:
        target += timedelta(days=1)
    return max(60.0, (target - now).total_seconds())


async def rolling_scheduler_loop(database: Database) -> None:
    await asyncio.sleep(5)
    while True:
        try:
            await asyncio.to_thread(run_rolling_schedule, database)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("rolling scheduler iteration failed")
        await asyncio.sleep(_next_three_am_delay())
