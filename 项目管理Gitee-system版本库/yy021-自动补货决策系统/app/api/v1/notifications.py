"""账号级站内通知 API。"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.security import get_current_user
from app.services import account_notifications

router = APIRouter()


class NotificationInput(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    type: str = Field(default="info", pattern="^(info|success|warning|error)$")
    createdAt: datetime | int | None = None
    href: str | None = Field(default=None, max_length=1000)


class ReadInput(BaseModel):
    read: bool = True


def _username(user: dict) -> str:
    username = str(user.get("sub") or "").strip()
    if not username:
        raise HTTPException(status_code=401, detail="缺少登录账号")
    return username


def _created_at(value: datetime | int | None) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)) and value > 0:
        seconds = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(seconds)
    return None


@router.get("")
async def list_notifications(
    limit: int = Query(100, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    items = await account_notifications.list_notifications(
        session,
        _username(user),
        limit=limit,
    )
    return {
        "items": items,
        "total": len(items),
        "unread": sum(1 for item in items if not item["read"]),
    }


@router.post("/upsert")
async def upsert_notification(
    body: NotificationInput,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    if user.get("token_type") != "service":
        raise HTTPException(status_code=403, detail="系统通知仅供内部任务写入")
    event = body.model_dump(exclude_none=True)
    event["createdAt"] = _created_at(body.createdAt) or datetime.now()
    item = await account_notifications.upsert_notification(
        session,
        _username(user),
        event,
    )
    return {"item": item}


@router.post("/{notification_id}/read")
async def set_read(
    notification_id: str,
    body: ReadInput,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    changed = await account_notifications.set_notification_read(
        session,
        _username(user),
        notification_id,
        body.read,
    )
    if not changed:
        raise HTTPException(status_code=404, detail="通知不存在")
    return {"ok": True}


@router.post("/{notification_id}/acknowledge")
async def acknowledge(
    notification_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    changed = await account_notifications.acknowledge_notification(
        session,
        _username(user),
        notification_id,
    )
    if not changed:
        raise HTTPException(status_code=404, detail="通知不存在")
    return {"ok": True}


@router.post("/read-all")
async def read_all(
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    updated = await account_notifications.mark_all_notifications_read(
        session,
        _username(user),
    )
    return {"ok": True, "updated": updated}


@router.delete("/read")
async def clear_read(
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    deleted = await account_notifications.clear_read_notifications(
        session,
        _username(user),
    )
    return {"ok": True, "deleted": deleted}
