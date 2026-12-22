"""Authenticated browser audit ingestion."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .. import audit, store
from ..security import get_current_user


router = APIRouter(prefix="/api/audit", tags=["audit"])


class VisitorAuditEvent(BaseModel):
    event_type: Literal["page_view", "click"] = "page_view"
    path: str = Field(default="", max_length=1000)
    page_title: str = Field(default="", max_length=300)
    target: str = Field(default="", max_length=500)
    referrer: str = Field(default="", max_length=1000)
    client_at: int | None = None


class VisitorAuditBatch(BaseModel):
    events: list[VisitorAuditEvent] = Field(default_factory=list, max_length=50)


@router.post("/visits/batch")
async def record_visitor_audit(
    body: VisitorAuditBatch,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    user_agent = str(request.headers.get("user-agent") or "")[:1000]
    events = [
        {
            "event_type": event.event_type,
            "path": event.path,
            "page_title": event.page_title,
            "target": event.target,
            "referrer": event.referrer,
            "user_agent": user_agent,
            "meta": {
                "client_at": event.client_at,
            },
        }
        for event in body.events
    ]
    recorded = store.add_visitor_audits(
        username=str(user.get("username") or ""),
        display_name=str(
            user.get("display_name") or user.get("username") or ""
        ),
        ip=audit.client_ip(request),
        events=events,
    )
    return {"recorded": recorded}
