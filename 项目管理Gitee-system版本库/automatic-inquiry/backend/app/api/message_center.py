"""Account-scoped realtime message center APIs."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import accounts, message_center_service, message_center_store, rbac, repo, store
from ..queue import queue
from ..security import get_current_user

router = APIRouter(prefix="/api/message-center", tags=["message-center"])


class MarkReadBody(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    conv_key: str = Field(min_length=1, max_length=512)
    message_id: str = Field(default="", max_length=512)


class TakeoverBody(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    conv_key: str = Field(min_length=1, max_length=512)
    enabled: bool = True


class ManualReplyBody(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    conv_key: str = Field(min_length=1, max_length=512)
    text: str = Field(min_length=1, max_length=50000)
    client_request_id: str | None = Field(default=None, max_length=128)
    campaign_id: int | None = None


class HistoryPageBody(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    conv_key: str = Field(min_length=1, max_length=512)
    count: int = Field(default=50, ge=1, le=100)


def _scope_ids(user: dict[str, Any]) -> list[int] | None:
    visible = rbac.visible_campaign_ids(user)
    return None if visible is None else sorted(visible)


def _safe_conversation(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "account_id": row.get("account_id"),
        "conv_key": row.get("conv_key"),
        "conv_name": row.get("conv_name") or row.get("peer_name") or row.get("conv_key"),
        "peer_name": row.get("peer_name") or "",
        "self_name": row.get("self_name") or "",
        "source_unread_count": int(row.get("source_unread_count") or 0),
        "unread_count": int(row.get("unread_count") or 0),
        "last_message_id": row.get("last_message_id") or "",
        "last_message_preview": row.get("last_message_preview") or "",
        "last_message_role": row.get("last_message_role") or "",
        "last_message_at": int(row.get("last_message_at") or 0),
        "source": row.get("source") or "1688-webim",
        "local_read_at": int(row.get("local_read_at") or 0),
        "manual_takeover": bool(row.get("manual_takeover")),
        "manual_takeover_by": row.get("manual_takeover_by") or "",
        "manual_takeover_at": int(row.get("manual_takeover_at") or 0),
    }


def _safe_message(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "account_id": row.get("account_id"),
        "conv_key": row.get("conv_key"),
        "message_id": row.get("message_id"),
        "source_message_id": row.get("source_message_id") or "",
        "client_message_id": row.get("client_message_id") or "",
        "source": row.get("source") or "1688-webim",
        "role": row.get("role") or "supplier",
        "sender_id": row.get("sender_id") or "",
        "sender_name": row.get("sender_name") or "",
        "receiver_id": row.get("receiver_id") or "",
        "receiver_name": row.get("receiver_name") or "",
        "sent_at": int(row.get("sent_at") or 0),
        "message_type": row.get("message_type") or "other",
        "text_content": row.get("text_content") or "",
        "image_url": row.get("image_url") or "",
        "link_url": row.get("link_url") or "",
        "raw_type": row.get("raw_type") or "",
        "send_status": row.get("send_status") or "received",
        "created_at": int(row.get("created_at") or 0),
        "updated_at": int(row.get("updated_at") or 0),
    }


def _campaign_links(
    user: dict[str, Any],
    rows: list[dict[str, Any]],
) -> dict[tuple[str, str], list[int]]:
    grouped: dict[str, list[str]] = {}
    for row in rows:
        grouped.setdefault(str(row.get("account_id") or ""), []).append(
            str(row.get("conv_key") or "")
        )
    output: dict[tuple[str, str], list[int]] = {}
    for account_id, keys in grouped.items():
        linked = repo.customer_campaign_ids(keys, account_id or None)
        for key, campaign_ids in linked.items():
            output[(account_id, key)] = sorted({int(item) for item in campaign_ids})
    return output


def _require_conversation_access(
    user: dict[str, Any],
    *,
    account_id: str,
    conv_key: str,
) -> dict[str, Any]:
    row = message_center_store.get_conversation(account_id, conv_key)
    if not row:
        raise HTTPException(status_code=404, detail="会话不存在或尚未同步")
    scope = _scope_ids(user)
    if scope is not None:
        linked = repo.customer_campaign_ids([conv_key], account_id).get(conv_key) or []
        if not set(map(int, linked)) & set(scope):
            raise HTTPException(status_code=404, detail="Not Found")
    return row


@router.get("/status")
async def status(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    account_items = accounts.list_accounts()
    ids = [item.id for item in account_items]
    sync_rows = {
        str(row["account_id"]): row
        for row in message_center_store.sync_statuses(ids)
    }
    account_status = []
    for item in account_items:
        row = sync_rows.get(item.id) or {}
        account_status.append({
            "id": item.id,
            "name": item.name,
            "source": row.get("source") or "1688-webim",
            "status": row.get("status") or "unknown",
            "sdk_version": row.get("sdk_version") or "",
            "login_ok": bool(row.get("login_ok")),
            "bound": bool(row.get("bound")),
            "queue_size": int(row.get("queue_size") or 0),
            "last_poll_at": int(row.get("last_poll_at") or 0),
            "last_reconcile_at": int(row.get("last_reconcile_at") or 0),
            "last_event_at": int(row.get("last_event_at") or 0),
            "last_error": row.get("last_error") or "",
        })
    return {
        "accounts": account_status,
        "counts": message_center_store.counts(),
        "capabilities": {
            "source": "1688-webim",
            "official_provider": False,
            "dom_fallback": True,
            "text_reply": True,
            "image_reply": False,
        },
    }


@router.get("/conversations")
async def conversations(
    account_id: str | None = None,
    keyword: str = "",
    category: str = "all",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    rows = message_center_store.list_conversations(
        account_id=str(account_id or ""),
        keyword=keyword,
        limit=5000,
    )
    scope = _scope_ids(user)
    links = _campaign_links(user, rows) if scope is not None else {}
    filtered: list[dict[str, Any]] = []
    for row in rows:
        key = (str(row.get("account_id") or ""), str(row.get("conv_key") or ""))
        linked = links.get(key, [])
        if scope is not None and not (set(linked) & set(scope)):
            continue
        if category == "unread" and int(row.get("unread_count") or 0) <= 0:
            continue
        if category == "takeover" and not bool(row.get("manual_takeover")):
            continue
        item = _safe_conversation(row)
        item["campaign_ids"] = linked
        filtered.append(item)
    total = len(filtered)
    return {
        "items": filtered[offset:offset + limit],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/messages")
async def messages(
    account_id: str,
    conv_key: str,
    limit: int = Query(200, ge=1, le=1000),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    _require_conversation_access(user, account_id=account_id, conv_key=conv_key)
    rows = message_center_store.get_messages(account_id, conv_key, limit=limit)
    return {"items": [_safe_message(row) for row in rows]}


@router.post("/history")
async def load_older_history(
    body: HistoryPageBody,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    _require_conversation_access(
        user, account_id=body.account_id, conv_key=body.conv_key,
    )
    return await message_center_service.load_older_history(
        body.account_id,
        body.conv_key,
        count=body.count,
    )


@router.post("/read")
async def mark_read(
    body: MarkReadBody,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    _require_conversation_access(user, account_id=body.account_id, conv_key=body.conv_key)
    result = message_center_store.mark_read(
        body.account_id, body.conv_key, body.message_id,
    )
    await message_center_service.publish_conversation_changed(
        body.account_id, body.conv_key,
    )
    return result


@router.post("/takeover")
async def takeover(
    body: TakeoverBody,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    conv = _require_conversation_access(
        user, account_id=body.account_id, conv_key=body.conv_key,
    )
    result = message_center_store.set_manual_takeover(
        body.account_id,
        body.conv_key,
        enabled=body.enabled,
        username=str(user.get("username") or ""),
    )
    store.add_audit(
        str(user.get("username") or ""),
        "message_center.takeover",
        {
            "account_id": body.account_id,
            "conv_key": body.conv_key,
            "conversation": conv.get("conv_name"),
            "enabled": body.enabled,
        },
        "ok",
    )
    await message_center_service.publish_conversation_changed(
        body.account_id, body.conv_key,
    )
    return result


@router.post("/replies")
async def manual_reply(
    body: ManualReplyBody,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="回复内容不能为空")
    conv = _require_conversation_access(
        user, account_id=body.account_id, conv_key=body.conv_key,
    )
    campaign_id = message_center_service.candidate_campaign_id(
        body.account_id,
        body.conv_key,
        preferred=body.campaign_id,
    )
    request_id = body.client_request_id or uuid.uuid4().hex
    message, created = message_center_service.create_pending_manual_reply(
        account_id=body.account_id,
        conv_key=body.conv_key,
        conv_name=str(conv.get("conv_name") or ""),
        text=text,
        username=str(user.get("username") or ""),
        display_name=str(
            conv.get("self_name")
            or user.get("display_name")
            or user.get("username")
            or ""
        ),
        client_request_id=request_id,
        campaign_id=campaign_id,
    )
    if not created:
        return {
            "message": _safe_message(message),
            "job": None,
            "idempotent": True,
        }
    job = await queue.submit(
        "send.text",
        {
            "text": text,
            "conv_key": body.conv_key,
            "conv_name": str(conv.get("conv_name") or ""),
            "campaign_id": campaign_id or 0,
            "_messageCenterMessageId": message["message_id"],
            "_messageCenterCampaignId": campaign_id,
        },
        str(user.get("username") or ""),
        priority=0,
        account_id=body.account_id,
    )
    store.add_audit(
        str(user.get("username") or ""),
        "message_center.reply",
        {
            "account_id": body.account_id,
            "conv_key": body.conv_key,
            "message_id": message["message_id"],
            "job_id": job.get("id"),
            "text": text[:500],
        },
        "queued",
    )
    await message_center_service.hub.publish({
        "type": "message",
        "account_id": body.account_id,
        "conv_key": body.conv_key,
        "message_id": message["message_id"],
        "action": "pending",
        "at": message_center_store.now_ms(),
    })
    return {
        "message": _safe_message(message),
        "job": job,
        "idempotent": False,
    }


@router.post("/sync")
async def sync_now(
    body: dict[str, Any] | None = None,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    requested = str((body or {}).get("account_id") or "").strip()
    targets = (
        [requested]
        if requested
        else [item.id for item in accounts.list_accounts()]
    )
    valid = {item.id for item in accounts.list_accounts()}
    results = []
    for account_id in targets:
        if account_id not in valid:
            raise HTTPException(status_code=404, detail=f"未知账户：{account_id}")
        try:
            results.append(
                await message_center_service.sync_account_now(account_id)
            )
        except Exception as exc:  # noqa: BLE001
            results.append({
                "ok": False,
                "account_id": account_id,
                "error": str(exc),
            })
    store.add_audit(
        str(user.get("username") or ""),
        "message_center.sync",
        {"accounts": targets},
        "ok" if all(item.get("ok") for item in results) else "partial",
    )
    return {"results": results}


def _event_allowed(
    user: dict[str, Any],
    event: dict[str, Any],
) -> bool:
    scope = _scope_ids(user)
    if scope is None:
        return True
    if event.get("type") in {"status", "heartbeat"}:
        return True
    account_id = str(event.get("account_id") or "")
    conv_key = str(event.get("conv_key") or "")
    if not account_id or not conv_key:
        return True
    linked = repo.customer_campaign_ids([conv_key], account_id).get(conv_key) or []
    return bool(set(map(int, linked)) & set(scope))


@router.get("/events")
async def events(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    async def stream():
        last = await asyncio.to_thread(message_center_store.mutation_signature)
        heartbeat = 0
        try:
            yield "event: ready\ndata: {\"ok\":true}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                await asyncio.sleep(1)
                current = await asyncio.to_thread(message_center_store.mutation_signature)
                if current != last:
                    last = current
                    yield "data: {\"type\":\"refresh\"}\n\n"
                    heartbeat = 0
                    continue
                heartbeat += 1
                if heartbeat >= 15:
                    yield "event: heartbeat\ndata: {}\n\n"
                    heartbeat = 0
        finally:
            pass

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

