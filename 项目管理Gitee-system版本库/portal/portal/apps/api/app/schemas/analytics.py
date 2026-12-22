"""门户分析请求模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class PresenceRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=80)
    path: str = Field("/dashboard", min_length=1, max_length=500)
    record_visit: bool = False


class AppAccessRequest(BaseModel):
    app_id: int
    path: str = Field("", max_length=500)
