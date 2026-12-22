"""Schemas for explicit cross-tenant resource sharing."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ResourceShareCreate(BaseModel):
    resource_type: Literal["app", "vm"]
    resource_id: int = Field(..., gt=0)
    target_tenant_ids: list[int] = Field(..., min_length=1, max_length=100)
    expires_at: datetime | None = None


class ResourceShareResponse(BaseModel):
    id: int
    resource_type: Literal["app", "vm"]
    resource_id: int
    resource_name: str
    owner_tenant_id: int
    owner_tenant_name: str
    target_tenant_id: int
    target_tenant_name: str
    status: str
    requested_by: int | None = None
    responded_by: int | None = None
    responded_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    local_role_ids: list[int] = Field(default_factory=list)


class ResourceShareRolesUpdate(BaseModel):
    iam_role_ids: list[int] = Field(default_factory=list)
