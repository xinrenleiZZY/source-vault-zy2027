"""采购进度适配层请求模型。"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class PersonCreate(BaseModel):
    name: str
    open_id: str = ""
    role: str = "采购"
    enabled: bool = True


class PersonUpdate(BaseModel):
    name: Optional[str] = None
    open_id: Optional[str] = None
    role: Optional[str] = None
    enabled: Optional[bool] = None
