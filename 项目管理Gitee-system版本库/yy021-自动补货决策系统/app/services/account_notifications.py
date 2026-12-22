"""账号级站内通知服务。

系统内失败/中断的后台任务、导出工单和同步日志会在通知列表刷新时自动
汇总为通知。通知按门户用户名隔离，已读与确认状态持久化到数据库。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account_notification import AccountNotification
from app.models.export_job import ExportJob
from app.models.portal_account import PortalAccount
from app.models.sync_log import SyncLog
from app.models.task_job import TaskJob

MAX_NOTIFICATIONS = 200
SYSTEM_SCAN_DAYS = 7
SYSTEM_SCAN_LIMIT = 50

TASK_KIND_LABELS = {
    "batch": "全量计算",
    "due": "到期计算",
    "level": "按等级计算",
    "single": "单产品计算",
    "task-hall-multi": "任务大厅批量任务",
    "task-hall-single": "任务大厅单 ASIN 任务",
    "cost-import": "产品成本导入",
}

SYNC_TYPE_LABELS = {
    "daily_full": "一键全量同步",
    "product": "产品同步",
    "product_tags": "标签同步",
    "sales": "销量同步",
    "inventory": "库存同步",
    "purchase_orders": "采购待到货",
    "box_quantity": "箱规同步",
    "sales_statistics": "销售统计",
    "fx_rate": "汇率",
    "monthly_lingxing": "领星月度回填",
    "profit_report": "经营利润报表",
    "daily_sales": "逐日销量",
    "purchase_sources": "采购计划/采购单",
    "logistics_arrival": "物流到货",
    "purchase_order_items": "采购单产品明细",
    "ad_campaign": "广告活动报表",
    "base_analysis": "基础数据分析",
    "acos": "ACOS 回填",
}


def _ms(value: datetime | None) -> int:
    return int(value.timestamp() * 1000) if value else 0


def notification_to_dict(row: AccountNotification) -> dict[str, Any]:
    return {
        "id": row.notification_key,
        "type": row.type,
        "title": row.title,
        "description": row.description,
        "href": row.href,
        "createdAt": _ms(row.created_at),
        "read": row.read_at is not None,
        "acknowledged": row.acknowledged_at is not None,
    }


def _short_error(raw: str | None, fallback: str) -> str:
    text = " ".join(str(raw or "").split())
    return (text or fallback)[:600]


async def _system_events(session: AsyncSession) -> list[dict[str, Any]]:
    cutoff = datetime.now() - timedelta(days=SYSTEM_SCAN_DAYS)
    events: list[dict[str, Any]] = []

    jobs = (
        await session.execute(
            select(TaskJob)
            .where(
                TaskJob.status.in_(("failed", "interrupted")),
                or_(TaskJob.completed_at >= cutoff, TaskJob.created_at >= cutoff),
            )
            .order_by(TaskJob.completed_at.desc())
            .limit(SYSTEM_SCAN_LIMIT)
        )
    ).scalars().all()
    for job in jobs:
        kind = job.kind or "calculation"
        label = TASK_KIND_LABELS.get(kind, "后台任务")
        failed = job.status == "failed"
        if kind.startswith("task-hall"):
            href = "/task-hall"
        elif kind == "cost-import":
            href = "/product-costs"
        else:
            href = "/calculation"
        detail = _short_error(
            job.error_message,
            "任务没有返回可读的错误信息，请到对应页面查看运行记录。",
        )
        params: dict[str, Any] = {}
        try:
            loaded = json.loads(job.params_json or "{}")
            if isinstance(loaded, dict):
                params = loaded
        except (TypeError, ValueError):
            pass
        asin = str(params.get("asin") or "").strip()
        if asin:
            detail = f"ASIN {asin}：{detail}"
        events.append(
            {
                "id": f"task-job:{job.job_id}",
                "type": "error" if failed else "warning",
                "title": f"{label}{'执行失败' if failed else '已中断'}",
                "description": detail,
                "href": href,
                "createdAt": job.completed_at or job.created_at or datetime.now(),
            }
        )

    exports = (
        await session.execute(
            select(ExportJob)
            .where(ExportJob.status == "failed", ExportJob.created_at >= cutoff)
            .order_by(ExportJob.finished_at.desc())
            .limit(SYSTEM_SCAN_LIMIT)
        )
    ).scalars().all()
    for job in exports:
        events.append(
            {
                "id": f"export-job:{job.job_id}",
                "type": "error",
                "title": f"导出失败：{job.source_label}",
                "description": _short_error(
                    job.error_message,
                    "导出工单生成失败，请到导出中心查看详情。",
                ),
                "href": "/export-center",
                "createdAt": job.finished_at or job.created_at or datetime.now(),
            }
        )

    sync_logs = (
        await session.execute(
            select(SyncLog)
            .where(
                SyncLog.status.in_(("failed", "interrupted")),
                SyncLog.level == "task",
                SyncLog.started_at >= cutoff,
            )
            .order_by(SyncLog.completed_at.desc())
            .limit(SYSTEM_SCAN_LIMIT)
        )
    ).scalars().all()
    for log in sync_logs:
        sync_type = log.sync_type or ""
        label = SYNC_TYPE_LABELS.get(sync_type, sync_type or "未知同步")
        failed = log.status == "failed"
        events.append(
            {
                "id": f"sync-log:{log.id}",
                "type": "error" if failed else "warning",
                "title": f"数据同步失败：{label}" if failed else f"数据同步已中断：{label}",
                "description": _short_error(
                    log.error_message,
                    "同步任务没有返回可读的错误信息，请到同步日志查看步骤详情。",
                ),
                "href": "/sync-logs",
                "createdAt": log.completed_at or log.started_at or datetime.now(),
            }
        )
    return events


async def _upsert(
    session: AsyncSession,
    username: str,
    event: dict[str, Any],
) -> None:
    key = str(event["id"])
    row = (
        await session.execute(
            select(AccountNotification).where(
                AccountNotification.username == username,
                AccountNotification.notification_key == key,
            )
        )
    ).scalar_one_or_none()
    now = datetime.now()
    if row is None:
        row = AccountNotification(
            username=username,
            notification_key=key,
            created_at=event.get("createdAt") or now,
        )
        session.add(row)
    elif row.dismissed_at is not None:
        # 用户清除过这条已读通知；同一业务事件不应在轮询时自动复活。
        return
    row.type = str(event.get("type") or "info")
    row.title = str(event.get("title") or "系统通知")[:300]
    row.description = str(event.get("description") or "")[:4000] or None
    row.href = str(event.get("href") or "")[:1000] or None
    row.updated_at = now


async def sync_system_notifications(session: AsyncSession, username: str) -> None:
    """把当前系统最近失败事件按账号幂等写入通知表。"""
    events = await _system_events(session)
    if not events:
        return
    keys = [str(event["id"]) for event in events]
    existing = (
        await session.execute(
            select(AccountNotification).where(
                AccountNotification.username == username,
                AccountNotification.notification_key.in_(keys),
            )
        )
    ).scalars().all()
    by_key = {row.notification_key: row for row in existing}
    now = datetime.now()
    changed = False
    for event in events:
        key = str(event["id"])
        row = by_key.get(key)
        if row is not None and row.dismissed_at is not None:
            continue
        if row is None:
            row = AccountNotification(
                username=username,
                notification_key=key,
                created_at=event.get("createdAt") or now,
            )
            session.add(row)
            by_key[key] = row
            changed = True
        values = {
            "type": str(event.get("type") or "info"),
            "title": str(event.get("title") or "系统通知")[:300],
            "description": str(event.get("description") or "")[:4000] or None,
            "href": str(event.get("href") or "")[:1000] or None,
        }
        if any(getattr(row, field) != value for field, value in values.items()):
            for field, value in values.items():
                setattr(row, field, value)
            row.updated_at = now
            changed = True
    if changed:
        await session.commit()


async def list_notifications(
    session: AsyncSession,
    username: str,
    *,
    limit: int = 100,
) -> list[dict[str, Any]]:
    await sync_system_notifications(session, username)
    rows = (
        await session.execute(
            select(AccountNotification)
                .where(
                    AccountNotification.username == username,
                    AccountNotification.dismissed_at.is_(None),
                )
            .order_by(AccountNotification.created_at.desc())
            .limit(max(1, min(limit, MAX_NOTIFICATIONS)))
        )
    ).scalars().all()
    return [notification_to_dict(row) for row in rows]


async def upsert_notification(
    session: AsyncSession,
    username: str,
    event: dict[str, Any],
) -> dict[str, Any]:
    await _upsert(session, username, event)
    await session.commit()
    row = (
        await session.execute(
            select(AccountNotification).where(
                AccountNotification.username == username,
                AccountNotification.notification_key == str(event["id"]),
            )
        )
    ).scalar_one()
    return notification_to_dict(row)


async def broadcast_notification(
    session: AsyncSession,
    event: dict[str, Any],
) -> int:
    """向当前已进入系统的全部门户账号发布同一条通知。"""
    usernames = (
        await session.execute(
            select(PortalAccount.username).order_by(PortalAccount.username)
        )
    ).scalars().all()
    for username in usernames:
        await _upsert(session, username, event)
    await session.commit()
    return len(usernames)


async def clear_read_notifications(session: AsyncSession, username: str) -> int:
    """清除当前账号全部已读通知；未读通知保持不变。"""
    now = datetime.now()
    result = await session.execute(
        update(AccountNotification)
        .where(
            AccountNotification.username == username,
            AccountNotification.read_at.is_not(None),
            AccountNotification.dismissed_at.is_(None),
        )
        .values(dismissed_at=now, updated_at=now)
    )
    await session.commit()
    return int(result.rowcount or 0)


async def set_notification_read(
    session: AsyncSession,
    username: str,
    notification_id: str,
    read: bool,
) -> bool:
    result = await session.execute(
        update(AccountNotification)
        .where(
            AccountNotification.username == username,
            AccountNotification.notification_key == notification_id,
            AccountNotification.dismissed_at.is_(None),
        )
        .values(read_at=datetime.now() if read else None, updated_at=datetime.now())
    )
    await session.commit()
    return bool(result.rowcount)


async def acknowledge_notification(
    session: AsyncSession,
    username: str,
    notification_id: str,
) -> bool:
    now = datetime.now()
    result = await session.execute(
        update(AccountNotification)
        .where(
            AccountNotification.username == username,
            AccountNotification.notification_key == notification_id,
            AccountNotification.dismissed_at.is_(None),
        )
        .values(read_at=now, acknowledged_at=now, updated_at=now)
    )
    await session.commit()
    return bool(result.rowcount)


async def mark_all_notifications_read(session: AsyncSession, username: str) -> int:
    now = datetime.now()
    result = await session.execute(
        update(AccountNotification)
        .where(
            AccountNotification.username == username,
            AccountNotification.read_at.is_(None),
            AccountNotification.dismissed_at.is_(None),
        )
        .values(read_at=now, updated_at=now)
    )
    await session.commit()
    return int(result.rowcount or 0)
