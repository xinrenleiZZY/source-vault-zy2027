"""读取由 JXSpace 网关写入的当前门户用户上下文。"""
from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from fastapi import Request


def request_actor(request: Request) -> dict[str, Any]:
    headers = request.headers
    username = unquote(headers.get("x-jxspace-username", "")).strip()
    display_name = unquote(
        headers.get("x-jxspace-display-name", "")
    ).strip()
    tenant_code = unquote(
        headers.get("x-jxspace-tenant-code", "")
    ).strip()
    uid = headers.get("x-jxspace-portal-uid", "").strip()
    tenant_id = headers.get("x-jxspace-tenant-id", "").strip()
    return {
        "portal_uid": uid,
        "username": username,
        "display_name": display_name or username or "未知用户",
        "tenant_id": tenant_id,
        "tenant_code": tenant_code,
    }


def actor_label(actor: dict[str, Any] | None) -> str:
    if not actor:
        return "system"
    return str(
        actor.get("display_name")
        or actor.get("username")
        or actor.get("portal_uid")
        or "system"
    )
