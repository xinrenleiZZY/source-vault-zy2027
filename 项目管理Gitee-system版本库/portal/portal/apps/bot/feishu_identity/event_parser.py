"""卡片点击事件字段提取。"""
from __future__ import annotations

from typing import Any


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def extract_card_action(event: Any) -> dict[str, str]:
    body = _get(event, "event") or {}
    header = _get(event, "header") or {}
    operator = _get(body, "operator") or {}
    action = _get(body, "action") or {}
    context = _get(body, "context") or {}
    value = _get(action, "value") or {}
    form_value = _get(action, "form_value") or {}

    open_id = str(_get(operator, "open_id") or "")
    if not open_id:
        user_id = _get(operator, "user_id") or {}
        open_id = str(_get(user_id, "open_id") or "")

    return {
        "event_id": str(_get(header, "event_id") or ""),
        "open_id": open_id,
        "union_id": str(_get(operator, "union_id") or ""),
        "action": str(_get(value, "action") or ""),
        "button_name": str(_get(action, "name") or ""),
        "form_value": form_value if isinstance(form_value, dict) else {},
        "campaign_id": str(_get(value, "campaign_id") or ""),
        "chat_id": str(_get(context, "open_chat_id") or ""),
        "message_id": str(_get(context, "open_message_id") or ""),
    }


def extract_event_app_id(event: Any) -> str:
    header = _get(event, "header") or {}
    return str(_get(header, "app_id") or "")


def mask_open_id(open_id: str) -> str:
    if not open_id:
        return "—"
    if len(open_id) <= 10:
        return open_id[:3] + "***"
    return open_id[:6] + "***" + open_id[-4:]
