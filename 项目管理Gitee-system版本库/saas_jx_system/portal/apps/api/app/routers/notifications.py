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
    NotificationDeliverResponse,
    NotificationDeliverRequest,
    NotificationItemResponse,
    NotificationListResponse,
    NotificationOperationResponse,
    NotificationReadAllResponse,
    NotificationReadRequest,
    NotificationUnreadCountResponse,
    NotificationUpsert,
)
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services.feishu import (
    PUBLIC_BASE,
    build_announcement_card,
    send_card_to_open_id,
)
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


@router.get(
    "",
    response_model=NotificationListResponse,
    summary="查询当前账号通知",
    description="按投递时间倒序返回当前租户、当前登录账号的通知，并统计未读数量。",
)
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


@router.get(
    "/unread-count",
    response_model=NotificationUnreadCountResponse,
    summary="查询当前账号未读数",
    description="返回当前登录账号在当前租户下的未读通知数量，供通知铃铛轮询。",
)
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


@router.post(
    "/deliver",
    response_model=NotificationDeliverResponse,
    summary="向当前账号投递通知",
    description=(
        "channels 包含 portal 时写入当前账号站内通知；包含 feishu 时向当前账号"
        "已绑定的飞书账号发送交互卡片。兼容字段 feishu_text 作为卡片正文。"
    ),
)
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
            content = str(body.feishu_text or body.description or "").strip()
            link = body.href or ""
            if link.startswith("/") and PUBLIC_BASE:
                link = f"{PUBLIC_BASE}{link}"
            card = build_announcement_card(
                title=body.title,
                content=content or body.description,
                announcement_type=body.type,
                href=(
                    link
                    if link.lower().startswith(("http://", "https://"))
                    else None
                ),
            )
            result = await send_card_to_open_id(binding.open_id, card)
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


@router.get(
    "/{notification_id}",
    response_model=NotificationItemResponse,
    summary="查询单条通知",
    description="读取当前账号的一条通知详情；无权读取其他租户或其他账号的通知。",
)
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


@router.post(
    "/upsert",
    status_code=status.HTTP_200_OK,
    response_model=NotificationItemResponse,
    summary="写入或更新当前账号通知",
    description="按通知 id 幂等写入或更新当前账号在当前租户的站内通知。",
)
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


@router.post(
    "/read-all",
    response_model=NotificationReadAllResponse,
    summary="全部标记已读",
    description="将当前账号在当前租户下的全部未读通知标记为已读。",
)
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


@router.post(
    "/{notification_id}/read",
    response_model=NotificationOperationResponse,
    summary="设置通知已读状态",
    description="将当前账号的一条通知设置为已读或未读。",
)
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


@router.post(
    "/{notification_id}/acknowledge",
    response_model=NotificationOperationResponse,
    summary="确认通知",
    description="将当前账号的一条通知同时标记为已读并确认。",
)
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
