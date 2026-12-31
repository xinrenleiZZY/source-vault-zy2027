"""Read-only DSH Host integration status for the web application."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter

from .. import config
from ..dsh_bridge import DSHBridgeClient, DSHBridgeError


router = APIRouter(prefix="/api/dsh", tags=["dsh"])


async def _safe_call(coro) -> dict[str, Any]:
    try:
        return {"ok": True, "data": await coro}
    except DSHBridgeError as exc:
        return {
            "ok": False,
            "error": {
                "code": exc.code,
                "message": str(exc),
                "retryable": exc.retryable,
                "status_code": exc.status_code,
                "request_id": exc.request_id,
            },
        }


@router.get("/status")
async def dsh_status() -> dict[str, Any]:
    client = DSHBridgeClient()
    result: dict[str, Any] = {
        "configured": client.configured,
        "base_url": client.base_url,
        "token_configured": bool(client.token),
        "timeout_sec": client.timeout,
    }
    if not client.configured:
        return result

    health, ready, capabilities = await asyncio.gather(
        _safe_call(client.healthz()),
        _safe_call(client.readyz()),
        _safe_call(client.capabilities()),
    )
    result.update({
        "reachable": bool(health.get("ok")),
        "health": health,
        "ready": ready,
        "capabilities": capabilities,
        "model": (
            capabilities.get("data", {}).get("model")
            if capabilities.get("ok") else None
        ),
        "images_supported": (
            capabilities.get("data", {}).get("supports", {}).get("images")
            if capabilities.get("ok") else None
        ),
    })
    return result
