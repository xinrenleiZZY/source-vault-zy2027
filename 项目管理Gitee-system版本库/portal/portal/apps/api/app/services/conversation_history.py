"""账号级小汇历史会话的单表存储。"""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, set_tenant_context
from app.models.analytics import AiConversation

MAX_MESSAGES_PER_CONVERSATION = 200


class ConversationNotFound(LookupError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def make_title(text: str) -> str:
    compact = " ".join((text or "").split()).strip()
    if not compact:
        return "新对话"
    return compact[:40] + ("…" if len(compact) > 40 else "")


def _metadata(row: AiConversation) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "title": row.title,
        "pinned": row.pinned_at is not None,
        "archived": row.archived_at is not None,
        "message_count": int(row.message_count or 0),
        "last_message_at": row.last_message_at,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _message_exists(
    messages: list[dict[str, Any]],
    *,
    role: str,
    client_message_id: str,
) -> bool:
    return any(
        item.get("role") == role
        and client_message_id
        and item.get("client_message_id") == client_message_id
        for item in messages
        if isinstance(item, dict)
    )


def _new_conversation(
    *,
    tenant_id: int,
    user_id: int,
    title: str,
) -> AiConversation:
    now = _now()
    return AiConversation(
        tenant_id=int(tenant_id),
        user_id=int(user_id),
        title=title,
        messages=[],
        message_count=0,
        last_message_at=now,
        created_at=now,
        updated_at=now,
    )


async def begin_exchange(
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int | None,
    client_message_id: str | None,
    query: str,
    images: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """创建/恢复会话并原子追加用户消息，返回会话元数据。"""
    message_id = str(client_message_id or "").strip()[:128] or uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        await set_tenant_context(db, tenant_id)
        row: AiConversation | None = None
        if conversation_id:
            row = (
                await db.execute(
                    select(AiConversation).where(
                        AiConversation.id == int(conversation_id),
                        AiConversation.tenant_id == int(tenant_id),
                        AiConversation.user_id == int(user_id),
                        AiConversation.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                raise ConversationNotFound("会话不存在或无权访问")
            if row.archived_at is not None:
                row.archived_at = None
                row.pinned_at = None
            if int(row.message_count or 0) >= MAX_MESSAGES_PER_CONVERSATION:
                row = None
        if row is None:
            row = _new_conversation(
                tenant_id=tenant_id,
                user_id=user_id,
                title=make_title(query),
            )
            db.add(row)
            await db.flush()

        messages = list(row.messages or [])
        model_history = compact_history(messages)
        stored = _message_exists(
            messages,
            role="user",
            client_message_id=message_id,
        )
        now = _now()
        if not stored:
            messages.append({
                "id": uuid.uuid4().hex,
                "client_message_id": message_id,
                "role": "user",
                "content": query,
                "images": list(images or []),
                "status": "success",
                "created_at": now.isoformat(),
            })
            row.messages = messages
            row.message_count = len(messages)
            row.last_message_at = now
            row.updated_at = now
        await db.commit()
        return {
            **_metadata(row),
            "client_message_id": message_id,
            "user_message_stored": not stored,
            "history": model_history,
        }


async def finish_exchange(
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int,
    client_message_id: str | None,
    answer: str,
    tools: list[dict[str, Any]] | None = None,
    status: str = "success",
    answer_mode: str | None = None,
    duration_ms: int | None = None,
) -> bool:
    """追加助手消息；相同 client_message_id 重试时不会重复保存。"""
    message_id = str(client_message_id or "").strip()[:128]
    async with AsyncSessionLocal() as db:
        await set_tenant_context(db, tenant_id)
        row = (
            await db.execute(
                select(AiConversation).where(
                    AiConversation.id == int(conversation_id),
                    AiConversation.tenant_id == int(tenant_id),
                    AiConversation.user_id == int(user_id),
                    AiConversation.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return False
        messages = list(row.messages or [])
        if _message_exists(
            messages,
            role="assistant",
            client_message_id=message_id,
        ):
            return False
        now = _now()
        messages.append({
            "id": uuid.uuid4().hex,
            "client_message_id": message_id,
            "role": "assistant",
            "content": answer,
            "images": [],
            "tools": list(tools or []),
            "status": status,
            "answer_mode": answer_mode,
            "duration_ms": duration_ms,
            "created_at": now.isoformat(),
        })
        row.messages = messages
        row.message_count = len(messages)
        row.last_message_at = now
        row.updated_at = now
        await db.commit()
        return True


async def list_conversations(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    scope: str = "active",
    q: str | None = None,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    await set_tenant_context(db, tenant_id)
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    filters = [
        AiConversation.tenant_id == int(tenant_id),
        AiConversation.user_id == int(user_id),
        AiConversation.deleted_at.is_(None),
    ]
    if scope == "archived":
        filters.append(AiConversation.archived_at.is_not(None))
    else:
        filters.append(AiConversation.archived_at.is_(None))
    keyword = " ".join((q or "").split()).strip()
    if keyword:
        filters.append(AiConversation.title.ilike(f"%{keyword[:100]}%"))

    total = int((
        await db.execute(
            select(func.count(AiConversation.id)).where(*filters)
        )
    ).scalar_one() or 0)
    order = (
        (
            AiConversation.last_message_at.desc(),
            AiConversation.id.desc(),
        )
        if scope == "archived"
        else (
            AiConversation.pinned_at.is_(None),
            AiConversation.pinned_at.desc(),
            AiConversation.last_message_at.desc(),
            AiConversation.id.desc(),
        )
    )
    rows = (
        await db.execute(
            select(
                AiConversation.id,
                AiConversation.title,
                AiConversation.pinned_at,
                AiConversation.archived_at,
                AiConversation.last_message_at,
                AiConversation.message_count,
                AiConversation.created_at,
                AiConversation.updated_at,
            )
            .where(*filters)
            .order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return {
        "scope": scope,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, math.ceil(total / page_size)) if total else 0,
        "items": [
            {
                "id": int(row.id),
                "title": row.title,
                "pinned": row.pinned_at is not None,
                "archived": row.archived_at is not None,
                "message_count": int(row.message_count or 0),
                "last_message_at": row.last_message_at,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }
            for row in rows
        ],
    }


async def get_conversation(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int,
) -> AiConversation:
    await set_tenant_context(db, tenant_id)
    row = (
        await db.execute(
            select(AiConversation).where(
                AiConversation.id == int(conversation_id),
                AiConversation.tenant_id == int(tenant_id),
                AiConversation.user_id == int(user_id),
                AiConversation.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise ConversationNotFound("会话不存在或无权访问")
    return row


async def conversation_detail(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int,
) -> dict[str, Any]:
    row = await get_conversation(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    return _metadata(row)


async def conversation_messages(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    row = await get_conversation(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    messages = list(row.messages or [])
    total = len(messages)
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    end = max(0, total - (page - 1) * page_size)
    start = max(0, end - page_size)
    items = messages[start:end]
    return {
        "conversation": _metadata(row),
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, math.ceil(total / page_size)) if total else 0,
        "has_more": start > 0,
        "items": items,
    }


async def update_conversation(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int,
    title: str | None = None,
    pinned: bool | None = None,
    archived: bool | None = None,
) -> dict[str, Any]:
    await set_tenant_context(db, tenant_id)
    row = await get_conversation(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    now = _now()
    if title is not None:
        cleaned = " ".join(title.split()).strip()[:120]
        if not cleaned:
            raise ValueError("会话标题不能为空")
        row.title = cleaned
    if pinned is not None:
        row.pinned_at = now if pinned else None
    if archived is not None:
        if archived:
            row.archived_at = now
            row.pinned_at = None
        else:
            row.archived_at = None
    row.updated_at = now
    await db.commit()
    return _metadata(row)


async def delete_conversation(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
    conversation_id: int,
) -> None:
    await set_tenant_context(db, tenant_id)
    row = await get_conversation(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    now = _now()
    row.deleted_at = now
    row.pinned_at = None
    row.archived_at = None
    row.updated_at = now
    await db.commit()


def compact_history(
    messages: list[dict[str, Any]],
    max_turns: int = 3,
) -> list[dict[str, str]]:
    """从持久化消息中生成最近 N 轮模型上下文。"""
    pairs: list[dict[str, str]] = []
    for item in messages[-max_turns * 2:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "")
        content = str(item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            pairs.append({"role": role, "content": content[:4000]})
    return pairs
