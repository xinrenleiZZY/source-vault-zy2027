"""
角色相关的 Pydantic schema。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, Field


# ============== 请求 ==============

class RoleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    role_code: Optional[str] = Field(None, min_length=1, max_length=64)
    description: Optional[str] = Field(None, max_length=200)
    # is_system 只能由系统设定，创建自定义角色一律 False


class RoleUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = Field(None, max_length=200)


# ============== 响应 ==============

class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    legacy_role_id: Optional[int] = None
    name: str
    role_code: str
    description: Optional[str] = None
    is_system: bool
    created_at: datetime


class RoleWithAppsResponse(RoleResponse):
    """带应用 id 列表的角色信息（用于应用可见角色编辑）"""
    app_ids: List[int] = []


class RoleWithUsersResponse(RoleResponse):
    """带成员 id 列表（预留）"""
    user_ids: List[int] = []
