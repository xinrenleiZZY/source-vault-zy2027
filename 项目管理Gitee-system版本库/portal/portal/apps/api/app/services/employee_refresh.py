"""Refresh confirmed HR employee snapshots without changing bindings."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, set_tenant_context
from app.models.employee_binding import EmployeeBinding
from app.services.hr_attendance import (
    EmployeeRecord,
    fetch_employee_by_id,
)

logger = logging.getLogger("portal-api.employee-refresh")


def binding_attendance_employee_id(binding: EmployeeBinding) -> str | None:
    details = binding.details
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    if not isinstance(details, dict):
        return None
    value = str(details.get("attendance_employee_id") or "").strip()
    return value or None


def apply_employee_record(
    binding: EmployeeBinding,
    record: EmployeeRecord,
) -> None:
    binding.employee_id = record.employee_id
    binding.employee_no = record.employee_no
    binding.real_name = record.real_name
    binding.real_name_normalized = record.real_name_normalized
    binding.department_name = record.department_name
    binding.job_title = record.job_title
    binding.details = record.details
    binding.updated_at = datetime.now(timezone.utc)


async def refresh_employee_binding(
    binding: EmployeeBinding,
    *,
    authorization: str | None,
) -> EmployeeRecord:
    record = await fetch_employee_by_id(
        company_id=binding.company_id,
        employee_id=binding.employee_id,
        attendance_employee_id=binding_attendance_employee_id(binding),
        authorization=authorization,
    )
    apply_employee_record(binding, record)
    return record


def _refresh_concurrency() -> int:
    try:
        return max(1, min(10, int(os.getenv("HR_EMPLOYEE_REFRESH_CONCURRENCY", "4"))))
    except ValueError:
        return 4


async def refresh_employee_bindings_best_effort(
    bindings: Iterable[EmployeeBinding],
    *,
    authorization: str | None,
) -> int:
    """Refresh announcement targets; failures keep the last good snapshot."""
    items = list(bindings)
    if not items:
        return 0
    semaphore = asyncio.Semaphore(_refresh_concurrency())

    async def load(binding: EmployeeBinding):
        async with semaphore:
            return await fetch_employee_by_id(
                company_id=binding.company_id,
                employee_id=binding.employee_id,
                attendance_employee_id=binding_attendance_employee_id(binding),
                authorization=authorization,
            )

    results = await asyncio.gather(
        *(load(binding) for binding in items),
        return_exceptions=True,
    )
    refreshed = 0
    for binding, result in zip(items, results, strict=True):
        if isinstance(result, Exception):
            logger.warning(
                "employee pre-send refresh skipped: binding_id=%s employee_id=%s error=%s",
                binding.id,
                binding.employee_id,
                str(result)[:300],
            )
            continue
        apply_employee_record(binding, result)
        refreshed += 1
    return refreshed


async def refresh_employee_after_login(
    *,
    tenant_id: int,
    legacy_user_id: int,
    access_token: str,
) -> None:
    """Best-effort background refresh after a successful login or tenant select."""
    if not tenant_id or not legacy_user_id or not access_token:
        return
    async with AsyncSessionLocal() as db:
        try:
            await set_tenant_context(db, tenant_id)
            binding = (
                await db.execute(
                    select(EmployeeBinding).where(
                        EmployeeBinding.tenant_id == tenant_id,
                        EmployeeBinding.user_id == legacy_user_id,
                    )
                )
            ).scalar_one_or_none()
            if binding is None:
                return
            await refresh_employee_binding(
                binding,
                authorization=f"Bearer {access_token}",
            )
            await db.commit()
            logger.info(
                "employee info refreshed after login: tenant_id=%s user_id=%s",
                tenant_id,
                legacy_user_id,
            )
        except Exception as exc:
            await db.rollback()
            logger.warning(
                "employee info refresh after login skipped: tenant_id=%s user_id=%s error=%s",
                tenant_id,
                legacy_user_id,
                str(exc)[:300],
            )
