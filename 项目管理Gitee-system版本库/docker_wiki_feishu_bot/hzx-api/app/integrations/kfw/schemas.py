"""开发部问题记录适配层请求模型。"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class RunRequest(BaseModel):
    date: Optional[str] = None
    refresh_roster: bool = False
    dry_run: Optional[bool] = None


class SchedulePatch(BaseModel):
    cron: Optional[str] = None
    enabled: Optional[bool] = None


class ConfigUpdate(BaseModel):
    content: str
    revision: str = ""
