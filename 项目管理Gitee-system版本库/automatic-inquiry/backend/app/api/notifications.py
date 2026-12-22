"""账号级通知：持久化已读、确认和归档状态。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import repo, store
from ..security import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class NotificationBody(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    type: str = Field(default="info", pattern="^(info|success|warning|error)$")
    category: str = Field(
        default="general",
        pattern="^(general|task_progress|recent_event)$",
    )
    createdAt: int | None = None
    href: str | None = Field(default=None, max_length=1000)


class ReadBody(BaseModel):
    read: bool = True


def _username(user: dict) -> str:
    username = str(user.get("username") or "").strip()
    if not username:
        raise HTTPException(status_code=401, detail="缺少登录账号")
    return username


@router.get("")
async def list_notifications(user: dict = Depends(get_current_user)) -> dict:
    username = _username(user)
    items = store.list_notifications(username)
    return {
        "items": items,
        "total": len(items),
        "dismissed_ids": store.list_dismissed_notification_ids(username),
    }


@router.post("/upsert")
async def upsert_notification(
    body: NotificationBody,
    user: dict = Depends(get_current_user),
) -> dict:
    prefs = store.get_user_preferences(_username(user), user.get("id"))
    if body.category == "task_progress" and not prefs["task_notifications"]:
        return {"item": None, "skipped": True}
    if body.category == "recent_event" and not prefs["recent_event_notifications"]:
        return {"item": None, "skipped": True}
    item = store.upsert_notification(
        _username(user),
        body.model_dump(exclude_none=True),
    )
    return {"item": item}


@router.post("/{notification_id}/read")
async def set_read(
    notification_id: str,
    body: ReadBody,
    user: dict = Depends(get_current_user),
) -> dict:
    changed = store.mark_notification_read(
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
    user: dict = Depends(get_current_user),
) -> dict:
    changed = store.acknowledge_notification(_username(user), notification_id)
    if not changed:
        raise HTTPException(status_code=404, detail="通知不存在")
    return {"ok": True}


@router.post("/read-all")
async def read_all(user: dict = Depends(get_current_user)) -> dict:
    count = store.mark_all_notifications_read(_username(user))
    return {"ok": True, "updated": count}


@router.delete("/read")
async def clear_read(user: dict = Depends(get_current_user)) -> dict:
    username = _username(user)
    count = store.clear_read_notifications(username)
    return {
        "ok": True,
        "deleted": count,
        "dismissed_ids": store.list_dismissed_notification_ids(username),
    }


@router.post("/sync-news")
async def sync_news(user: dict = Depends(get_current_user)) -> dict:
    """把仪表盘最近事件同步成当前门户账号的通知。"""
    username = _username(user)
    prefs = store.get_user_preferences(username, user.get("id"))
    if not prefs["recent_event_notifications"]:
        return {
            "ok": True,
            "synced": 0,
            "items": store.list_notifications(username),
            "disabled": True,
        }
    news = repo.news(50)
    synced = store.sync_news_notifications(username, news)
    return {
        "ok": True,
        "synced": len(synced),
        "items": store.list_notifications(username),
    }
