"""路由通用依赖"""

from __future__ import annotations

import hmac
from typing import Optional

from fastapi import Header, HTTPException, status

from app.config import settings
from app.sync import run_sync


async def api_token_guard(
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> None:
    """可选 API 令牌：未配置 API_TOKEN 时完全开放"""
    if not settings.api_token:
        return
    provided = (x_api_token or "").strip()
    if not provided or not hmac.compare_digest(provided, settings.api_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Token 无效或缺失（请求头 X-API-Token）",
        )


async def sync_first() -> dict:
    """业务 API 每次收到请求先同步一次最新 UPC 情况（入库后再响应）"""
    if not settings.sync_on_request:
        return {"status": "skipped", "reason": "sync_on_request=false"}
    return await run_sync("api_request")


def envelope(code: int, message: str, data: dict | list | None = None, meta: dict | None = None) -> dict:
    return {"code": code, "message": message, "data": data, "meta": meta or {}}
