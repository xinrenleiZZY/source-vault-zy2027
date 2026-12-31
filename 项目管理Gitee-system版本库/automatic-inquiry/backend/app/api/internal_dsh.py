"""Trusted internal DSH endpoints used by the Windows Node Bridge."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from .. import config, store
from ..dsh_bridge import DSHBridgeError
from ..dsh_service import DSHService


router = APIRouter(prefix="/api/internal/dsh", tags=["internal-dsh"])
service = DSHService()


def _require_token(value: str) -> None:
    expected = config.AI_GATEWAY_TOKEN
    if not expected:
        raise HTTPException(status_code=503, detail="DSH 内部接口未配置服务令牌")
    if not hmac.compare_digest(str(value or ""), str(expected)):
        raise HTTPException(status_code=401, detail="DSH 内部接口令牌无效")


def _error(exc: DSHBridgeError) -> HTTPException:
    status = exc.status_code if 400 <= exc.status_code < 600 else 502
    return HTTPException(
        status_code=status,
        detail={
            "code": exc.code,
            "message": str(exc),
            "retryable": exc.retryable,
            "request_id": exc.request_id,
            "details": exc.details,
        },
    )


class EnsureSessionBody(BaseModel):
    campaign_id: int = Field(gt=0)
    conv_key: str = Field(min_length=1, max_length=512)
    account_id: str = Field(default="no1", min_length=1, max_length=64)
    scope: dict[str, Any]
    supplier_ref: str = Field(min_length=1, max_length=512)
    title: str | None = Field(default=None, max_length=200)
    policy: dict[str, Any] | None = None
    ttl_seconds: int = Field(default=2_592_000, ge=60)


class SessionOperationBody(BaseModel):
    campaign_id: int = Field(gt=0)
    conv_key: str = Field(min_length=1, max_length=512)
    body: dict[str, Any] = Field(default_factory=dict)
    approved_facts: list[dict[str, Any]] | None = None
    idempotency_key: str | None = Field(default=None, max_length=512)
    request_id: str | None = Field(default=None, max_length=128)
    reason: str = Field(default="ais_reset", max_length=1000)
    keep_supplier_profile: bool = True


@router.post("/sessions/ensure")
async def ensure_session(
    body: EnsureSessionBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return await service.ensure_session(
            campaign_id=body.campaign_id,
            conv_key=body.conv_key,
            account_id=body.account_id,
            scope=body.scope,
            supplier_ref=body.supplier_ref,
            title=body.title,
            policy=body.policy,
            ttl_seconds=body.ttl_seconds,
        )
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.post("/messages")
async def append_messages(
    body: SessionOperationBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return await service.append_messages(
            body.campaign_id,
            body.conv_key,
            body.body,
            idempotency_key=body.idempotency_key,
            request_id=body.request_id,
        )
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.post("/analyze")
async def analyze(
    body: SessionOperationBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return await service.analyze(
            body.campaign_id,
            body.conv_key,
            body.body,
            idempotency_key=body.idempotency_key,
            request_id=body.request_id,
        )
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.post("/reply")
async def reply(
    body: SessionOperationBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return await service.reply(
            body.campaign_id,
            body.conv_key,
            body.body,
            idempotency_key=body.idempotency_key,
            request_id=body.request_id,
        )
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.post("/commits")
async def commit(
    body: SessionOperationBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return await service.commit(
            body.campaign_id,
            body.conv_key,
            body.body,
            approved_facts=body.approved_facts,
            idempotency_key=body.idempotency_key,
            request_id=body.request_id,
        )
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.post("/reset")
async def reset_session(
    body: SessionOperationBody,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return await service.reset_session(
            body.campaign_id,
            body.conv_key,
            reason=body.reason,
            keep_supplier_profile=body.keep_supplier_profile,
        )
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.get("/rebuild-context")
async def rebuild_context(
    campaign_id: int,
    conv_key: str,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    try:
        return service.rebuild_context(campaign_id, conv_key)
    except DSHBridgeError as exc:
        raise _error(exc) from exc


@router.get("/audit")
async def audit(
    campaign_id: int | None = None,
    session_id: str = "",
    limit: int = 100,
    x_ais_agent_token: str = Header(default=""),
) -> dict:
    _require_token(x_ais_agent_token)
    return {
        "items": store.list_dsh_calls(
            campaign_id=campaign_id,
            session_id=session_id,
            limit=limit,
        )
    }
