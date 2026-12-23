from __future__ import annotations

import asyncio
import logging
from uuid import uuid4

from sqlalchemy import select

from .db import Database
from .connector_sync_jobs import (
    SyncAlreadyRunningError,
    claim_sync_job,
    finish_sync_job,
)
from .feishu_sync import FeishuSyncService
from .models import AttendanceCompany, AuditEvent, FeishuConnector


logger = logging.getLogger(__name__)


def run_connector_sync(database: Database) -> dict[str, int]:
    synced = 0
    skipped = 0
    failed = 0
    with database.session_factory() as session:
        companies = session.scalars(
            select(AttendanceCompany)
            .where(AttendanceCompany.status == "ACTIVE")
            .order_by(AttendanceCompany.company_id)
        ).all()
        for company in companies:
            connector = session.scalar(
                select(FeishuConnector)
                .where(
                    FeishuConnector.company_id == company.company_id,
                    FeishuConnector.status == "ACTIVE",
                )
                .order_by(
                    FeishuConnector.is_default.desc(),
                    FeishuConnector.created_at,
                )
            )
            if connector is None:
                skipped += 1
                continue
            try:
                job = claim_sync_job(
                    session,
                    company_id=company.company_id,
                    connector_id=connector.connector_id,
                    created_by="system-connector-sync",
                )
            except SyncAlreadyRunningError:
                skipped += 1
                continue
            try:
                result = FeishuSyncService(session, connector).sync()
                summary = {
                    "groups": result.groups,
                    "employees": result.employees,
                    "shifts": result.shifts,
                    "tenant_key": result.tenant_key,
                    "inferred_shift_employees": result.inferred_shift_employees,
                    "warnings": result.warnings,
                }
                finish_sync_job(
                    session,
                    job.job_id,
                    status="SUCCESS",
                    summary=summary,
                )
                session.add(
                    AuditEvent(
                        audit_id=str(uuid4()),
                        company_id=company.company_id,
                        portal_tenant_id="0",
                        portal_uid="system-connector-sync",
                        operator_name="飞书自动同步任务",
                        action="connector.auto_sync",
                        event_kind="BUSINESS",
                        object_type="feishu_connector",
                        object_id=connector.connector_id,
                        detail=summary,
                        request_id="connector-auto-sync",
                    )
                )
                session.commit()
                synced += 1
            except Exception as exc:
                finish_sync_job(
                    session,
                    job.job_id,
                    status="FAILED",
                    error=str(exc),
                )
                failed += 1
                logger.exception(
                    "automatic connector sync failed: company=%s connector=%s",
                    company.company_id,
                    connector.connector_id,
                )
    summary = {"synced": synced, "skipped": skipped, "failed": failed}
    logger.info("automatic connector sync finished: %s", summary)
    return summary


async def connector_sync_loop(
    database: Database,
    interval_hours: float,
) -> None:
    await asyncio.sleep(20)
    interval_seconds = max(300.0, interval_hours * 3600)
    while True:
        try:
            await asyncio.to_thread(run_connector_sync, database)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("automatic connector sync iteration failed")
        await asyncio.sleep(interval_seconds)
