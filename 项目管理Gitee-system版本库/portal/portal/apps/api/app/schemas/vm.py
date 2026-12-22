"""虚拟机 Pydantic schema"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional, List

from pydantic import BaseModel, ConfigDict, Field


class VMCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    ip: str = Field(..., min_length=1, max_length=100)
    port: int = Field(3389, ge=1, le=65535)
    username: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    sort_order: int = 0
    enabled: bool = True
    role_ids: Optional[List[int]] = Field(default=None, description="旧 roles.id 兼容字段")
    iam_role_ids: Optional[List[int]] = Field(default=None, description="IAM 角色 ID")


class VMUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    ip: Optional[str] = Field(None, min_length=1, max_length=100)
    port: Optional[int] = Field(None, ge=1, le=65535)
    username: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    sort_order: Optional[int] = None
    enabled: Optional[bool] = None


class VMRolesUpdate(BaseModel):
    role_ids: List[int] = Field(default_factory=list)
    iam_role_ids: Optional[List[int]] = None


class VMResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    tenant_name: Optional[str] = None
    owner_tenant_id: int
    owner_tenant_name: Optional[str] = None
    access_scope: Literal["owned", "shared"] = "owned"
    name: str
    ip: str
    port: int
    username: Optional[str] = None
    password_configured: bool = False
    description: Optional[str] = None
    sort_order: int
    enabled: bool
    created_at: datetime
    updated_at: datetime
    roles: List[dict] = []
    iam_role_ids: List[int] = []
    legacy_role_ids: List[int] = []
    is_favorite: bool = False
    total_connections: int = 0
    today_connections: int = 0
    is_in_use: bool = False
    current_user_id: Optional[int] = None
    current_user_name: Optional[str] = None
    current_user_ip: Optional[str] = None
    current_session_id: Optional[int] = None
    connected_at: Optional[datetime] = None
    active_owned_by_me: bool = False
    is_pending: bool = False
    pending_session_id: Optional[int] = None
    pending_user_name: Optional[str] = None
    pending_since: Optional[datetime] = None
    pending_owned_by_me: bool = False
