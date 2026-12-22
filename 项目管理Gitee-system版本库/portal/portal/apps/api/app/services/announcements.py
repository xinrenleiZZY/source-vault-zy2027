"""Tenant-scoped announcement delivery to account inboxes."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import IAMUser, IAMUserTenant
from app.iam.service import Principal, write_audit
from app.models.notification import (
    Notification,
    PortalAnnouncement,
    PortalAnnouncementRecipient,
)
from app.schemas.notification import AnnouncementSendRequest
from app.services.notifications import now_ms


async def _recipients(
    db: AsyncSession, principal: Principal, req: AnnouncementSendRequest
) -> list[IAMUser]:
    query = (
        select(IAMUser)
        .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
        .where(
            IAMUserTenant.tenant_id == principal.tenant_id,
            IAMUserTenant.status == "active",
            IAMUserTenant.deleted_at.is_(None),
            IAMUser.status == "active",
            IAMUser.deleted_at.is_(None),
        )
    )
    if req.audience_type == "users":
        query = query.where(IAMUser.id.in_(req.user_ids))
    else:
        # Service/api accounts keep their explicit operational inboxes and do
        # not receive employee-facing announcements by default.
        query = query.where(IAMUser.user_type == "person")
    users = list((await db.execute(query.order_by(IAMUser.id.asc()))).scalars().unique().all())
    if req.audience_type == "users" and len(users) != len(set(req.user_ids)):
        raise HTTPException(400, "部分指定账号不存在或不属于当前租户")
    if not users:
        raise HTTPException(400, "当前受众没有可接收公告的账号")
    return users


async def send_announcement(
    db: AsyncSession,
    principal: Principal,
    req: AnnouncementSendRequest,
) -> dict:
    users = await _recipients(db, principal, req)
    now = datetime.now(timezone.utc)
    announcement = PortalAnnouncement(
        tenant_id=principal.tenant_id,
        title=req.title,
        content=req.content,
        type=req.type,
        href=req.href,
        audience_type=req.audience_type,
        audience_meta={"user_ids": [int(user.id) for user in users]},
        status="sent",
        created_by=principal.user_id,
        sent_at=now,
    )
    db.add(announcement)
    await db.flush()
    notification_id = f"announcement-{announcement.id}"
    timestamp = now_ms()
    for user in users:
        db.add(
            Notification(
                tenant_id=principal.tenant_id,
                username=user.username,
                id=notification_id,
                type=req.type,
                title=req.title,
                description=req.content,
                href=req.href,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        db.add(
            PortalAnnouncementRecipient(
                announcement_id=announcement.id,
                user_id=user.id,
                tenant_id=principal.tenant_id,
                notification_id=notification_id,
            )
        )
    await write_audit(
        db,
        principal,
        "portal",
        "announcement_send",
        "portal_announcement",
        str(announcement.id),
        after={
            "audience_type": req.audience_type,
            "recipient_count": len(users),
        },
    )
    await db.commit()
    return {
        "id": int(announcement.id),
        "tenant_id": int(announcement.tenant_id),
        "title": announcement.title,
        "audience_type": announcement.audience_type,
        "recipient_count": len(users),
        "created_at": announcement.created_at,
        "sent_at": announcement.sent_at,
    }


async def list_sent_announcements(
    db: AsyncSession, principal: Principal, limit: int = 100
) -> list[dict]:
    recipient_count = (
        select(
            PortalAnnouncementRecipient.announcement_id,
            func.count(PortalAnnouncementRecipient.user_id).label("recipient_count"),
        )
        .group_by(PortalAnnouncementRecipient.announcement_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                PortalAnnouncement,
                func.coalesce(recipient_count.c.recipient_count, 0),
            )
            .outerjoin(
                recipient_count,
                recipient_count.c.announcement_id == PortalAnnouncement.id,
            )
            .where(PortalAnnouncement.tenant_id == principal.tenant_id)
            .order_by(PortalAnnouncement.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [
        {
            "id": int(item.id),
            "title": item.title,
            "content": item.content,
            "type": item.type,
            "href": item.href,
            "audience_type": item.audience_type,
            "status": item.status,
            "recipient_count": int(count or 0),
            "created_by": int(item.created_by) if item.created_by else None,
            "created_at": item.created_at,
            "sent_at": item.sent_at,
        }
        for item, count in rows
    ]
