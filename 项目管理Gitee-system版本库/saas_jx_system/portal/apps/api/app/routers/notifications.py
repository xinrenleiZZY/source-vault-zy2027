"""账号级通知接口：列表、写入、已读与确认。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.feishu import FeishuBinding
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import (
    NotificationDeliverRequest,
    NotificationReadRequest,
    NotificationUpsert,
)
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services.feishu import PUBLIC_BASE, send_text_to_open_id
from app.services.notifications import (
    now_ms,
    serialize_notification,
    upsert_notification,
)


router = APIRouter(
    prefix="/notifications",
    tags=["notifications"],
    dependencies=[Depends(require_permission("portal:notification:read"))],
)


@router.get("")
async def list_notifications(
    limit: int = Query(100, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = int(current_user.iam_tenant_id)
    items = list(
        (
            await db.execute(
                select(Notification)
                .where(
                    Notification.tenant_id == tenant_id,
                    Notification.username == current_user.username,
                )
                .order_by(Notification.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    serialized = [serialize_notification(item) for item in items]
    return {
        "items": serialized,
        "total": len(serialized),
        "unread_count": sum(1 for item in serialized if not item["read"]),
    }


@router.get("/unread-count")
async def unread_notification_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Lightweight polling endpoint used while the notification panel is closed."""
    count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.tenant_id == int(current_user.iam_tenant_id),
                Notification.username == current_user.username,
                Notification.read_at.is_(None),
            )
        )
    ).scalar_one()
    return {"unread_count": int(count or 0)}


@router.post("/deliver")
async def deliver_notification(
    body: NotificationDeliverRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """向当前 JWT 登录账户同时投递门户通知和飞书提醒。"""
    channels = set(body.channels)
    item = None
    if "portal" in channels:
        item = await upsert_notification(
            db,
            int(current_user.iam_tenant_id),
            current_user.username,
            body,
        )
        await db.commit()

    feishu_delivery: dict = {
        "requested": "feishu" in channels,
        "status": "not_requested",
        "message": "",
    }
    if "feishu" in channels:
        binding = (
            await db.execute(
                select(FeishuBinding).where(
                    FeishuBinding.user_id == current_user.id
                )
            )
        ).scalar_one_or_none()
        if binding is None or not binding.open_id:
            feishu_delivery.update({
                "status": "skipped_no_binding",
                "message": "当前账号尚未绑定飞书",
            })
        else:
            text = str(body.feishu_text or "").strip()
            if not text:
                link = body.href or ""
                if link.startswith("/") and PUBLIC_BASE:
                    link = f"{PUBLIC_BASE}{link}"
                parts = [f"【{body.title}】"]
                if body.description:
                    parts.append(body.description.strip())
                if link:
                    parts.append(f"详情：{link}")
                text = "\n".join(parts)
            result = await send_text_to_open_id(binding.open_id, text)
            feishu_delivery.update({
                "status": "sent" if result.ok else "failed",
                "message": result.message,
            })

    return {
        "ok": (
            ("portal" not in channels or item is not None)
            and (
                "feishu" not in channels
                or feishu_delivery["status"] == "sent"
            )
        ),
        "item": serialize_notification(item) if item is not None else None,
        "delivery": {
            "portal": "portal" in channels,
            "feishu": feishu_delivery,
        },
    }


@router.get("/{notification_id}")
async def get_notification(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = int(current_user.iam_tenant_id)
    item = (
        await db.execute(
            select(Notification).where(
                Notification.tenant_id == tenant_id,
                Notification.username == current_user.username,
                Notification.id == notification_id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "通知不存在")
    return {"item": serialize_notification(item)}


@router.post("/upsert", status_code=status.HTTP_200_OK)
async def upsert(
    body: NotificationUpsert,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    item = await upsert_notification(
        db,
        int(current_user.iam_tenant_id),
        current_user.username,
        body,
    )
    await db.commit()
    return {"item": serialize_notification(item)}


@router.post("/read-all")
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = int(current_user.iam_tenant_id)
    timestamp = now_ms()
    rows = (
        await db.execute(
            select(Notification).where(
                Notification.username == current_user.username,
                Notification.tenant_id == tenant_id,
                Notification.read_at.is_(None),
            )
        )
    ).scalars().all()
    for item in rows:
        item.read_at = timestamp
        item.updated_at = timestamp
    await db.commit()
    return {"ok": True, "updated": len(rows)}


@router.post("/{notification_id}/read")
async def set_read(
    notification_id: str,
    body: NotificationReadRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = int(current_user.iam_tenant_id)
    item = (
        await db.execute(
            select(Notification).where(
                Notification.username == current_user.username,
                Notification.tenant_id == tenant_id,
                Notification.id == notification_id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "通知不存在")
    timestamp = now_ms()
    item.read_at = timestamp if body.read else None
    item.updated_at = timestamp
    await db.commit()
    return {"ok": True}


@router.post("/{notification_id}/acknowledge")
async def acknowledge(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tenant_id = int(current_user.iam_tenant_id)
    item = (
        await db.execute(
            select(Notification).where(
                Notification.username == current_user.username,
                Notification.tenant_id == tenant_id,
                Notification.id == notification_id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "通知不存在")
    timestamp = now_ms()
    item.read_at = timestamp
    item.acknowledged_at = timestamp
    item.updated_at = timestamp
    await db.commit()
    return {"ok": True}
