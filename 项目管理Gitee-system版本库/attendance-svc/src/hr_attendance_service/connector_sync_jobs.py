from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import FeishuSyncJob


class SyncAlreadyRunningError(RuntimeError):
    pass


def _timeout_minutes() -> int:
    try:
        return max(5, int(os.getenv("FEISHU_SYNC_STALE_MINUTES", "120")))
    except ValueError:
        return 120


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def normalize_stale_sync_jobs(
    session: Session,
    *,
    company_id: str | None = None,
) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=_timeout_minutes())
    query = select(FeishuSyncJob).where(FeishuSyncJob.status == "RUNNING")
    if company_id:
        query = query.where(FeishuSyncJob.company_id == company_id)
    stale = [
        job
        for job in session.scalars(query).all()
        if _aware(job.started_at) < cutoff
    ]
    if not stale:
        return
    now = datetime.now(timezone.utc)
    for job in stale:
        job.status = "FAILED"
        job.finished_at = now
        job.error = "同步任务超时或服务重启，锁已自动释放，请重新执行更新。"
    session.commit()


def claim_sync_job(
    session: Session,
    *,
    company_id: str,
    connector_id: str,
    created_by: str | None,
) -> FeishuSyncJob:
    normalize_stale_sync_jobs(session, company_id=company_id)
    running = session.scalar(
        select(FeishuSyncJob).where(
            FeishuSyncJob.company_id == company_id,
            FeishuSyncJob.status == "RUNNING",
        )
    )
    if running:
        raise SyncAlreadyRunningError(
            f"company {company_id} already has a running Feishu sync"
        )
    job = FeishuSyncJob(
        job_id=str(uuid4()),
        company_id=company_id,
        connector_id=connector_id,
        status="RUNNING",
        created_by=created_by,
        started_at=datetime.now(timezone.utc),
    )
    session.add(job)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SyncAlreadyRunningError(
            f"company {company_id} already has a running Feishu sync"
        ) from exc
    return job


def finish_sync_job(
    session: Session,
    job_id: str,
    *,
    status: str,
    summary: dict[str, Any] | None = None,
    error: str | None = None,
) -> FeishuSyncJob | None:
    job = session.get(FeishuSyncJob, job_id)
    if not job:
        return None
    job.status = status
    job.finished_at = datetime.now(timezone.utc)
    job.summary = summary or {}
    job.error = error[:2000] if error else None
    session.commit()
    return job


def latest_sync_job(session: Session, company_id: str) -> FeishuSyncJob | None:
    normalize_stale_sync_jobs(session, company_id=company_id)
    return session.scalar(
        select(FeishuSyncJob)
        .where(FeishuSyncJob.company_id == company_id)
        .order_by(FeishuSyncJob.started_at.desc())
        .limit(1)
    )


def sync_job_dict(job: FeishuSyncJob | None) -> dict[str, Any]:
    if not job:
        return {
            "status": "IDLE",
            "running": False,
            "job_id": None,
            "connector_id": None,
            "started_at": None,
            "finished_at": None,
            "summary": {},
            "error": None,
        }
    return {
        "status": job.status,
        "running": job.status == "RUNNING",
        "job_id": job.job_id,
        "connector_id": job.connector_id,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "summary": job.summary or {},
        "error": job.error,
    }
