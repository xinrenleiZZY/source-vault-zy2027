"""Tenant-scoped announcement delivery to account inboxes."""
from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_tenant_context
from app.iam.models import IAMUser, IAMUserTenant
from app.iam.service import Principal, write_audit
from app.models.employee_binding import EmployeeBinding
from app.models.feishu import FeishuBinding
from app.models.notification import (
    Notification,
    PortalAnnouncement,
    PortalAnnouncementRecipient,
    PortalNotificationNameMapping,
)
from app.schemas.notification import (
    AnnouncementDraftRequest,
    AnnouncementSendRequest,
)
from app.services.employee_refresh import refresh_employee_bindings_best_effort
from app.services.notifications import now_ms
from app.services.feishu import (
    PUBLIC_BASE,
    build_announcement_card,
    send_card_to_open_id,
    send_card_with_app_credentials,
)
from app.services.feishu_targets import FeishuTarget, select_feishu_target
from app.services.user_name_resolution import (
    UserNameResolutionError,
    resolve_employee_names,
    resolve_user_names,
)


def _announcement_href(item: PortalAnnouncement) -> str | None:
    link = (item.href or "").strip()
    if not link:
        return None
    if link.startswith("/") and PUBLIC_BASE:
        return f"{PUBLIC_BASE}{link}"
    if re.match(r"^https?://", link, re.IGNORECASE):
        return link
    return None


def _feishu_concurrency() -> int:
    try:
        return max(1, min(20, int(os.getenv("FEISHU_ANNOUNCEMENT_CONCURRENCY", "5"))))
    except ValueError:
        return 5


async def _portal_user_name_directory(
    db: AsyncSession,
    principal: Principal,
) -> list[dict[str, object]]:
    user_rows = (
        await db.execute(
            select(
                IAMUser.id,
                IAMUser.username,
                IAMUser.display_name,
                IAMUser.legacy_user_id,
            )
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .where(
                IAMUserTenant.tenant_id == principal.tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
            )
        )
    ).all()
    legacy_ids = [
        int(row.legacy_user_id)
        for row in user_rows
        if row.legacy_user_id
    ]
    employee_names: dict[int, str] = {}
    if legacy_ids:
        employee_rows = (
            await db.execute(
                select(EmployeeBinding.user_id, EmployeeBinding.real_name).where(
                    EmployeeBinding.tenant_id == principal.tenant_id,
                    EmployeeBinding.user_id.in_(legacy_ids),
                )
            )
        ).all()
        employee_names = {
            int(legacy_user_id): str(real_name)
            for legacy_user_id, real_name in employee_rows
            if real_name
        }
    return [
        {
            "user_uid": int(row.id),
            "username": str(row.username),
            "display_name": row.display_name,
            "employee_name": (
                employee_names.get(int(row.legacy_user_id))
                if row.legacy_user_id
                else None
            ),
        }
        for row in user_rows
    ]


async def _resolve_name_mappings(
    db: AsyncSession,
    principal: Principal,
    user_names: list[str],
    *,
    employee_only: bool = False,
    authorization: str | None = None,
) -> tuple[list[int], list[dict[str, object]]]:
    directory = await _portal_user_name_directory(db, principal)

    def resolve_current():
        return (
            resolve_employee_names(user_names, directory)
            if employee_only
            else resolve_user_names(user_names, directory)
        )

    try:
        resolved = resolve_current()
    except UserNameResolutionError as exc:
        resolution_error: UserNameResolutionError | None = exc
        if (
            employee_only
            and exc.code == "user_not_found"
            and authorization is not None
        ):
            tenant_bindings = list(
                (
                    await db.execute(
                        select(EmployeeBinding).where(
                            EmployeeBinding.tenant_id == principal.tenant_id
                        )
                    )
                ).scalars().all()
            )
            refreshed = await refresh_employee_bindings_best_effort(
                tenant_bindings,
                authorization=authorization,
            )
            if refreshed:
                directory = await _portal_user_name_directory(db, principal)
                try:
                    resolved = resolve_current()
                    resolution_error = None
                except UserNameResolutionError as retry_exc:
                    resolution_error = retry_exc
        if resolution_error is not None:
            if resolution_error.code in {"ambiguous_name", "duplicate_name"}:
                raise HTTPException(409, str(resolution_error)) from resolution_error
            raise HTTPException(400, str(resolution_error)) from resolution_error

    now = datetime.now(timezone.utc)
    for item in resolved:
        statement = (
            insert(PortalNotificationNameMapping)
            .values(
                tenant_id=principal.tenant_id,
                original_name=item.input_name,
                normalized_name=item.normalized_name,
                user_id=item.user_uid,
                match_field=item.match_field,
                created_by=principal.user_id,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_portal_notification_name_mapping",
                set_={
                    "original_name": item.input_name,
                    "match_field": item.match_field,
                    "updated_at": now,
                },
            )
        )
        await db.execute(statement)

    user_uids = list(dict.fromkeys(item.user_uid for item in resolved))
    mappings = [
        {
            "input_name": item.input_name,
            "normalized_name": item.normalized_name,
            "user_uid": item.user_uid,
            "username": item.username,
            "display_name": item.display_name,
            "match_field": item.match_field,
        }
        for item in resolved
    ]
    return user_uids, mappings


async def _recipients(
    db: AsyncSession,
    principal: Principal,
    audience_type: str,
    user_ids: list[int],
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
    if audience_type == "users":
        query = query.where(IAMUser.id.in_(user_ids))
    else:
        # Service/api accounts keep their explicit operational inboxes and do
        # not receive employee-facing announcements by default.
        query = query.where(IAMUser.user_type == "person")
    users = list((await db.execute(query.order_by(IAMUser.id.asc()))).scalars().unique().all())
    if audience_type == "users" and len(users) != len(set(user_ids)):
        raise HTTPException(400, "部分指定账号不存在或不属于当前租户")
    if not users:
        raise HTTPException(400, "当前受众没有可接收公告的账号")
    return users


async def _validate_draft_recipients(
    db: AsyncSession,
    principal: Principal,
    req: AnnouncementDraftRequest,
) -> tuple[list[int], list[dict[str, object]]]:
    selected = list(req.selected_user_ids)
    name_mappings: list[dict[str, object]] = []
    if req.audience_type == "users" and req.employee_names:
        selected, name_mappings = await _resolve_name_mappings(
            db,
            principal,
            req.employee_names,
            employee_only=True,
        )
    elif req.audience_type == "users" and req.user_names:
        selected, name_mappings = await _resolve_name_mappings(
            db,
            principal,
            req.user_names,
        )
    if req.audience_type != "users" or not selected:
        return selected, name_mappings
    count = (
        await db.execute(
            select(func.count(IAMUser.id))
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .where(
                IAMUser.id.in_(selected),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
                IAMUserTenant.tenant_id == principal.tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    if int(count or 0) != len(set(selected)):
        raise HTTPException(400, "部分指定账号不存在或不属于当前租户")
    return selected, name_mappings


def _draft_view(item: PortalAnnouncement) -> dict:
    meta = item.audience_meta or {}
    user_uids = (
        list(meta.get("user_ids") or [])
        if item.audience_type == "users"
        else []
    )
    return {
        "id": int(item.id),
        "title": item.title,
        "content": item.content,
        "type": item.type,
        "href": item.href,
        "audience_type": item.audience_type,
        "user_uids": [int(value) for value in user_uids],
        "user_names": list(meta.get("user_names") or []),
        "employee_names": list(meta.get("employee_names") or []),
        "name_mappings": list(meta.get("name_mappings") or []),
        "sync_feishu": bool(item.sync_feishu),
        "status": item.status,
        "created_by": int(item.created_by) if item.created_by else None,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


async def save_announcement_draft(
    db: AsyncSession,
    principal: Principal,
    req: AnnouncementDraftRequest,
    draft_id: int | None = None,
) -> dict:
    selected_user_ids, name_mappings = await _validate_draft_recipients(
        db,
        principal,
        req,
    )
    now = datetime.now(timezone.utc)
    draft: PortalAnnouncement | None = None
    if draft_id is not None:
        existing_target = (
            await db.execute(
                select(PortalAnnouncement).where(
                    PortalAnnouncement.id == draft_id,
                    PortalAnnouncement.tenant_id == principal.tenant_id,
                    PortalAnnouncement.created_by == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if existing_target is None:
            raise HTTPException(404, "草稿不存在")
        if existing_target.status == "draft":
            draft = existing_target
    if draft is None:
        # A stale browser tab may still hold the ID of a draft that was
        # already sent. Saving again forks a new draft instead of mutating or
        # failing against the sent announcement.
        draft = PortalAnnouncement(
            tenant_id=principal.tenant_id,
            created_by=principal.user_id,
            status="draft",
            created_at=now,
        )
        db.add(draft)
    draft.title = req.title.strip()
    draft.content = req.content.strip() if req.content and req.content.strip() else None
    draft.type = req.type
    draft.href = req.href.strip() if req.href and req.href.strip() else None
    draft.audience_type = req.audience_type
    draft.audience_meta = {
        "user_ids": selected_user_ids,
        "user_names": req.user_names if req.audience_type == "users" else [],
        "employee_names": (
            req.employee_names if req.audience_type == "users" else []
        ),
        "name_mappings": name_mappings,
    }
    draft.sync_feishu = req.sync_feishu
    draft.updated_at = now
    await db.flush()
    await write_audit(
        db,
        principal,
        "portal",
        "announcement_draft_save",
        "portal_announcement",
        str(draft.id),
        after={
            "audience_type": req.audience_type,
            "selected_user_count": len(selected_user_ids),
            "requested_name_count": len(req.user_names),
            "requested_employee_count": len(req.employee_names),
        },
    )
    await db.commit()
    return _draft_view(draft)


async def list_announcement_drafts(
    db: AsyncSession,
    principal: Principal,
    limit: int = 100,
) -> list[dict]:
    rows = (
        await db.execute(
            select(PortalAnnouncement)
            .where(
                PortalAnnouncement.tenant_id == principal.tenant_id,
                PortalAnnouncement.created_by == principal.user_id,
                PortalAnnouncement.status == "draft",
            )
            .order_by(PortalAnnouncement.updated_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [_draft_view(item) for item in rows]


async def send_announcement(
    db: AsyncSession,
    principal: Principal,
    req: AnnouncementSendRequest,
    *,
    authorization: str | None = None,
) -> dict:
    if req.draft_id is not None:
        existing_target = (
            await db.execute(
                select(PortalAnnouncement).where(
                    PortalAnnouncement.id == req.draft_id,
                    PortalAnnouncement.tenant_id == principal.tenant_id,
                    PortalAnnouncement.created_by == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if existing_target is None:
            raise HTTPException(404, "草稿不存在")
        if existing_target.status == "sent":
            return _send_result(existing_target, already_sent=True)
        if existing_target.status != "draft":
            raise HTTPException(404, "草稿不存在或已归档")
    else:
        existing_target = None

    selected_user_ids = list(req.selected_user_ids)
    name_mappings: list[dict[str, object]] = []
    if req.audience_type == "users" and req.employee_names:
        selected_user_ids, name_mappings = await _resolve_name_mappings(
            db,
            principal,
            req.employee_names,
            employee_only=True,
            authorization=authorization,
        )
    elif req.audience_type == "users" and req.user_names:
        selected_user_ids, name_mappings = await _resolve_name_mappings(
            db,
            principal,
            req.user_names,
        )
    users = await _recipients(
        db,
        principal,
        req.audience_type,
        selected_user_ids,
    )
    recipient_legacy_ids = [
        int(user.legacy_user_id)
        for user in users
        if user.legacy_user_id
    ]
    if recipient_legacy_ids:
        employee_bindings = list(
            (
                await db.execute(
                    select(EmployeeBinding).where(
                        EmployeeBinding.tenant_id == principal.tenant_id,
                        EmployeeBinding.user_id.in_(recipient_legacy_ids),
                    )
                )
            ).scalars().all()
        )
        await refresh_employee_bindings_best_effort(
            employee_bindings,
            authorization=authorization,
        )
    now = datetime.now(timezone.utc)
    announcement = (
        existing_target
        if existing_target is not None
        else PortalAnnouncement(
            tenant_id=principal.tenant_id,
            created_by=principal.user_id,
            created_at=now,
        )
    )
    if req.draft_id is None:
        db.add(announcement)
    announcement.title = req.title.strip()
    announcement.content = req.content.strip() if req.content and req.content.strip() else None
    announcement.type = req.type
    announcement.href = req.href.strip() if req.href and req.href.strip() else None
    announcement.audience_type = req.audience_type
    announcement.audience_meta = {
        "user_ids": [int(user.id) for user in users],
        "user_names": req.user_names if req.audience_type == "users" else [],
        "employee_names": (
            req.employee_names if req.audience_type == "users" else []
        ),
        "name_mappings": name_mappings,
    }
    announcement.sync_feishu = req.sync_feishu
    announcement.feishu_sent_count = 0
    announcement.feishu_unbound_count = 0
    announcement.feishu_failed_count = 0
    announcement.status = "sent"
    announcement.sent_at = now
    announcement.archived_at = None
    announcement.updated_at = now
    await db.flush()
    notification_id = f"announcement-{announcement.id}"
    timestamp = now_ms()
    recipient_rows: dict[int, PortalAnnouncementRecipient] = {}
    for user in users:
        db.add(
            Notification(
                tenant_id=principal.tenant_id,
                username=user.username,
                id=notification_id,
                type=req.type,
                title=req.title,
                description=announcement.content,
                href=announcement.href,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        recipient = PortalAnnouncementRecipient(
            announcement_id=announcement.id,
            user_id=user.id,
            tenant_id=principal.tenant_id,
            notification_id=notification_id,
            feishu_status="not_requested",
        )
        db.add(recipient)
        recipient_rows[int(user.id)] = recipient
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
            "sync_feishu": req.sync_feishu,
            "requested_name_count": len(req.user_names),
            "requested_employee_count": len(req.employee_names),
        },
    )
    await db.commit()

    if req.sync_feishu:
        # The session may acquire a different pooled connection after commit.
        # Reapply the RLS tenant before querying bindings or updating delivery
        # status, otherwise the update sees zero rows and raises StaleDataError.
        await set_tenant_context(db, principal.tenant_id)
        legacy_to_iam = {
            int(user.legacy_user_id): int(user.id)
            for user in users
            if user.legacy_user_id
        }
        binding_rows = (
            await db.execute(
                select(FeishuBinding.user_id, FeishuBinding.open_id).where(
                    FeishuBinding.user_id.in_(list(legacy_to_iam))
                )
            )
        ).all()
        open_id_by_iam_uid = {
            legacy_to_iam[int(legacy_user_id)]: open_id
            for legacy_user_id, open_id in binding_rows
            if int(legacy_user_id) in legacy_to_iam and open_id
        }
        employee_rows = (
            await db.execute(
                select(
                    EmployeeBinding.user_id,
                    EmployeeBinding.company_id,
                    EmployeeBinding.details,
                ).where(
                    EmployeeBinding.tenant_id == principal.tenant_id,
                    EmployeeBinding.user_id.in_(list(legacy_to_iam)),
                )
            )
        ).all()
        employee_by_iam_uid = {
            legacy_to_iam[int(legacy_user_id)]: (company_id, details)
            for legacy_user_id, company_id, details in employee_rows
            if int(legacy_user_id) in legacy_to_iam
        }
        target_by_iam_uid: dict[int, FeishuTarget] = {}
        for user in users:
            iam_uid = int(user.id)
            target = select_feishu_target(
                open_id_by_iam_uid.get(iam_uid),
                employee_by_iam_uid.get(iam_uid),
            )
            if target is not None:
                target_by_iam_uid[iam_uid] = target

        card = build_announcement_card(
            title=announcement.title,
            content=announcement.content,
            announcement_type=announcement.type,
            href=_announcement_href(announcement),
        )
        semaphore = asyncio.Semaphore(_feishu_concurrency())

        async def deliver(target: FeishuTarget):
            async with semaphore:
                if target.configuration_error:
                    raise RuntimeError(target.configuration_error)
                if target.source == "notification_binding":
                    return await send_card_to_open_id(target.open_id, card)
                return await send_card_with_app_credentials(
                    target.open_id,
                    card,
                    app_id=str(target.app_id),
                    app_secret=str(target.app_secret),
                )

        delivery_users = [
            user for user in users if int(user.id) in target_by_iam_uid
        ]
        results = await asyncio.gather(
            *[
                deliver(target_by_iam_uid[int(user.id)])
                for user in delivery_users
            ],
            return_exceptions=True,
        )
        result_by_uid = {
            int(user.id): result
            for user, result in zip(delivery_users, results, strict=True)
        }
        sent_count = 0
        unbound_count = 0
        failed_count = 0
        for user in users:
            recipient = recipient_rows[int(user.id)]
            target = target_by_iam_uid.get(int(user.id))
            if target is None:
                unbound_count += 1
                recipient.feishu_status = "skipped_no_binding"
                recipient.feishu_message = "未绑定飞书通知，且没有可用的员工考勤机器人"
                continue
            result = result_by_uid[int(user.id)]
            if isinstance(result, Exception):
                failed_count += 1
                recipient.feishu_status = "failed"
                recipient.feishu_message = str(result)[:1000]
                continue
            if result.ok:
                sent_count += 1
                recipient.feishu_status = "sent"
                recipient.feishu_message = result.message or target.source
                recipient.feishu_sent_at = datetime.now(timezone.utc)
            else:
                failed_count += 1
                recipient.feishu_status = "failed"
                recipient.feishu_message = (result.message or result.code)[:1000]

        announcement.feishu_sent_count = sent_count
        announcement.feishu_unbound_count = unbound_count
        announcement.feishu_failed_count = failed_count
        announcement.updated_at = datetime.now(timezone.utc)
        await write_audit(
            db,
            principal,
            "portal",
            "announcement_feishu_sync",
            "portal_announcement",
            str(announcement.id),
            after={
                "sent_count": sent_count,
                "unbound_count": unbound_count,
                "failed_count": failed_count,
            },
        )
        await db.commit()

    return _send_result(announcement)


def _send_result(
    announcement: PortalAnnouncement,
    *,
    already_sent: bool = False,
) -> dict:
    meta = announcement.audience_meta or {}
    user_ids = list(
        meta.get("user_ids") or []
    )
    return {
        "id": int(announcement.id),
        "tenant_id": int(announcement.tenant_id),
        "title": announcement.title,
        "audience_type": announcement.audience_type,
        "user_uids": (
            [int(value) for value in user_ids]
            if announcement.audience_type == "users"
            else []
        ),
        "user_names": list(meta.get("user_names") or []),
        "employee_names": list(meta.get("employee_names") or []),
        "name_mappings": list(meta.get("name_mappings") or []),
        "recipient_count": len(user_ids),
        "sync_feishu": bool(announcement.sync_feishu),
        "feishu_sent_count": int(announcement.feishu_sent_count or 0),
        "feishu_unbound_count": int(announcement.feishu_unbound_count or 0),
        "feishu_failed_count": int(announcement.feishu_failed_count or 0),
        "created_at": announcement.created_at,
        "sent_at": announcement.sent_at,
        "already_sent": already_sent,
    }


async def archive_announcement(
    db: AsyncSession,
    principal: Principal,
    announcement_id: int,
) -> dict:
    announcement = (
        await db.execute(
            select(PortalAnnouncement).where(
                PortalAnnouncement.id == announcement_id,
                PortalAnnouncement.tenant_id == principal.tenant_id,
                PortalAnnouncement.status == "sent",
            )
        )
    ).scalar_one_or_none()
    if announcement is None:
        raise HTTPException(404, "发送记录不存在或已归档")
    now = datetime.now(timezone.utc)
    announcement.status = "archived"
    announcement.archived_at = now
    announcement.updated_at = now
    await write_audit(
        db,
        principal,
        "portal",
        "announcement_archive",
        "portal_announcement",
        str(announcement.id),
        after={"status": "archived"},
    )
    await db.commit()
    return {"ok": True, "id": int(announcement.id)}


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
            .where(PortalAnnouncement.status == "sent")
            .order_by(
                func.coalesce(
                    PortalAnnouncement.sent_at,
                    PortalAnnouncement.created_at,
                ).desc()
            )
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
            "user_uids": [
                int(value)
                for value in ((item.audience_meta or {}).get("user_ids") or [])
            ] if item.audience_type == "users" else [],
            "user_names": list(
                (item.audience_meta or {}).get("user_names") or []
            ),
            "employee_names": list(
                (item.audience_meta or {}).get("employee_names") or []
            ),
            "name_mappings": list(
                (item.audience_meta or {}).get("name_mappings") or []
            ),
            "status": item.status,
            "recipient_count": int(count or 0),
            "sync_feishu": bool(item.sync_feishu),
            "feishu_sent_count": int(item.feishu_sent_count or 0),
            "feishu_unbound_count": int(item.feishu_unbound_count or 0),
            "feishu_failed_count": int(item.feishu_failed_count or 0),
            "created_by": int(item.created_by) if item.created_by else None,
            "created_at": item.created_at,
            "sent_at": item.sent_at,
            "updated_at": item.updated_at,
        }
        for item, count in rows
    ]
