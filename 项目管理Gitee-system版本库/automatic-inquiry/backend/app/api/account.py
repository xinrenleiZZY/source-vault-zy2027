"""Portal account preferences, personal usage, and readable model catalog."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import ai_usage, store
from ..security import get_current_user


router = APIRouter(prefix="/api/account", tags=["account"])


class PreferencesBody(BaseModel):
    theme: str = "system"
    language: str = "system"
    timezone: str = "Asia/Shanghai"
    task_notifications: bool = True
    recent_event_notifications: bool = True


def _username(user: dict) -> str:
    username = str(user.get("username") or "").strip()
    if not username:
        raise HTTPException(status_code=401, detail="缺少登录账号")
    return username


@router.get("/preferences")
async def get_preferences(user: dict = Depends(get_current_user)) -> dict:
    return {
        "preferences": store.get_user_preferences(
            _username(user), user.get("id")
        )
    }


@router.put("/preferences")
async def update_preferences(
    body: PreferencesBody,
    user: dict = Depends(get_current_user),
) -> dict:
    try:
        preferences = store.update_user_preferences(
            _username(user),
            user.get("id"),
            body.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(
        _username(user),
        "account.preferences.update",
        body.model_dump(),
        "ok",
    )
    return {"preferences": preferences}


@router.get("/models")
async def list_readable_models(
    user: dict = Depends(get_current_user),
) -> dict:
    return {
        "items": store.list_ai_models(False),
        "default": store.get_default_ai_model(),
        "routes": store.get_ai_model_routes(),
    }


@router.get("/usage")
async def personal_usage(
    frm: int | None = None,
    to: int | None = None,
    provider_id: str = "",
    model_config_id: int | None = None,
    source: str = "",
    account_id: str = "",
    status: str = "",
    limit: int = 100,
    user: dict = Depends(get_current_user),
) -> dict:
    filters = {
        "frm": frm,
        "to": to,
        "provider_id": provider_id,
        "model_config_id": model_config_id,
        "source": source,
        "account_id": account_id,
        "status": status,
        "portal_username": _username(user),
    }
    return {
        **ai_usage.usage_overview(**filters),
        "items": ai_usage.list_calls(limit=limit, **filters),
    }
