"""Unified security policy and intervention-case services."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import IAMSecurityCase, IAMSecurityPolicy
from app.iam.settings import get_settings
from app.validation import password_error


DEFAULT_POLICY: dict[str, Any] = {
    "enforce_initial_password": True,
    "password_min_length": 8,
    "password_max_length": 24,
    "password_expire_days": None,
    "user_lock_failures": 5,
    "ip_lock_failures": 20,
    "user_lock_minutes": 15,
    "ip_lock_minutes": 10,
    "reminder_channels": ["banner", "inbox"],
    "status": "enabled",
}


def validate_password_for_policy(
    password: str, policy: dict[str, Any]
) -> None:
    if error := password_error(password):
        raise ValueError(error)
    minimum = max(8, int(policy.get("password_min_length") or 8))
    maximum = min(24, int(policy.get("password_max_length") or 24))
    if len(password) < minimum or len(password) > maximum:
        raise ValueError(f"密码长度必须为 {minimum}～{maximum} 位")


def password_expiration(policy: dict[str, Any]) -> datetime | None:
    days = policy.get("password_expire_days")
    if not days:
        return None
    return datetime.now(timezone.utc) + timedelta(days=int(days))


def serialize_policy(policy: IAMSecurityPolicy | None) -> dict[str, Any]:
    if policy is None:
        return {**DEFAULT_POLICY, "tenant_id": None, "is_default": True}
    return {
        "tenant_id": int(policy.tenant_id),
        "enforce_initial_password": bool(policy.enforce_initial_password),
        "password_min_length": int(policy.password_min_length),
        "password_max_length": int(policy.password_max_length),
        "password_expire_days": policy.password_expire_days,
        "user_lock_failures": int(policy.user_lock_failures),
        "ip_lock_failures": int(policy.ip_lock_failures),
        "user_lock_minutes": int(policy.user_lock_minutes),
        "ip_lock_minutes": int(policy.ip_lock_minutes),
        "reminder_channels": list(policy.reminder_channels or []),
        "status": policy.status,
        "is_default": False,
        "updated_at": policy.updated_at.isoformat() if policy.updated_at else None,
        "updated_by": policy.updated_by,
    }


async def get_security_policy(
    db: AsyncSession, tenant_id: int
) -> dict[str, Any]:
    policy = (
        await db.execute(
            select(IAMSecurityPolicy).where(
                IAMSecurityPolicy.tenant_id == int(tenant_id)
            )
        )
    ).scalar_one_or_none()
    return serialize_policy(policy)


async def ensure_security_policy(
    db: AsyncSession, tenant_id: int
) -> IAMSecurityPolicy:
    policy = (
        await db.execute(
            select(IAMSecurityPolicy).where(
                IAMSecurityPolicy.tenant_id == int(tenant_id)
            )
        )
    ).scalar_one_or_none()
    if policy is not None:
        return policy
    policy = IAMSecurityPolicy(
        tenant_id=int(tenant_id),
        enforce_initial_password=True,
        password_min_length=8,
        password_max_length=24,
        password_expire_days=None,
        user_lock_failures=5,
        ip_lock_failures=20,
        user_lock_minutes=15,
        ip_lock_minutes=10,
        reminder_channels=["banner", "inbox"],
        status="enabled",
    )
    db.add(policy)
    await db.flush()
    return policy


def serialize_case(item: IAMSecurityCase) -> dict[str, Any]:
    return {
        "id": int(item.id),
        "case_no": item.case_no,
        "tenant_id": int(item.tenant_id),
        "case_type": item.case_type,
        "severity": item.severity,
        "target_type": item.target_type,
        "target_id": item.target_id,
        "target_label": item.target_label,
        "reason": item.reason,
        "status": item.status,
        "occurred_at": item.occurred_at.isoformat() if item.occurred_at else None,
        "expires_at": item.expires_at.isoformat() if item.expires_at else None,
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
        "resolved_by": item.resolved_by,
        "resolution": item.resolution,
        "metadata": item.details or {},
    }


async def upsert_security_case(
    db: AsyncSession,
    *,
    tenant_id: int,
    case_type: str,
    target_type: str,
    target_id: str,
    target_label: str | None,
    reason: str,
    severity: str = "warning",
    duration_minutes: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> IAMSecurityCase:
    now = datetime.now(timezone.utc)
    item = (
        await db.execute(
            select(IAMSecurityCase).where(
                IAMSecurityCase.tenant_id == int(tenant_id),
                IAMSecurityCase.case_type == case_type,
                IAMSecurityCase.target_type == target_type,
                IAMSecurityCase.target_id == target_id,
                IAMSecurityCase.status == "open",
                (IAMSecurityCase.expires_at.is_(None))
                | (IAMSecurityCase.expires_at > now),
            )
        )
    ).scalars().first()
    expires_at = now + timedelta(minutes=duration_minutes) if duration_minutes else None
    if item is None:
        item = IAMSecurityCase(
            case_no=f"SEC-{now:%Y%m%d}-{uuid.uuid4().hex[:8].upper()}",
            tenant_id=int(tenant_id),
            case_type=case_type,
            severity=severity,
            target_type=target_type,
            target_id=target_id,
            target_label=target_label,
            reason=reason,
            status="open",
            expires_at=expires_at,
            details=metadata or {},
        )
        db.add(item)
    else:
        item.reason = reason
        item.severity = severity
        item.target_label = target_label or item.target_label
        item.expires_at = expires_at or item.expires_at
        item.details = metadata or item.details
        item.updated_at = now
    await db.flush()
    return item


async def clear_login_lock(target_type: str, target_value: str) -> None:
    from redis.asyncio import from_url

    if target_type == "user":
        prefix = "iam:fail:user:"
    elif target_type == "ip":
        prefix = "iam:fail:ip:"
    else:
        return
    digest = hashlib.sha256(target_value.encode()).hexdigest()
    key = f"{prefix}{digest}"
    try:
        redis = from_url(get_settings().redis_url, decode_responses=True)
        async with redis:
            await redis.delete(key)
    except Exception:
        pass
    try:
        from app.iam import service as iam_service

        iam_service._local_failures.pop(key, None)  # type: ignore[attr-defined]
    except Exception:
        pass
