"""Trusted internal endpoint used by the Windows Node Bridge."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from .. import ai_gateway, config


router = APIRouter(prefix="/api/internal/ai", tags=["internal-ai"])


class GatewayBody(BaseModel):
    route_key: str = "other"
    messages: list[dict[str, Any]]
    temperature: float = 0.2
    max_tokens: int = Field(default=2048, ge=1, le=128000)
    json_mode: bool = False
    model_id: int | None = None
    thinking: dict[str, Any] | None = None
    reasoning_effort: str | None = None
    trace: dict[str, Any] = Field(default_factory=dict)


@router.post("/chat")
async def internal_chat(
    body: GatewayBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    expected = config.AI_GATEWAY_TOKEN
    if not expected:
        raise HTTPException(status_code=503, detail="AI Gateway 未配置内部令牌")
    if not hmac.compare_digest(x_ais_agent_token, expected):
        raise HTTPException(status_code=401, detail="AI Gateway 内部令牌无效")
    if not body.messages:
        raise HTTPException(status_code=400, detail="messages 不能为空")
    try:
        return await ai_gateway.chat(
            route_key=body.route_key,
            messages=body.messages,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            json_mode=body.json_mode,
            model_id=body.model_id,
            thinking=body.thinking,
            reasoning_effort=body.reasoning_effort,
            trace=body.trace,
        )
    except ai_gateway.AIGatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
