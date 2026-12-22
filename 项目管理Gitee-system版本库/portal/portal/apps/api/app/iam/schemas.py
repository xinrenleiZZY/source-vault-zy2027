"""Request/response schemas for the versioned IAM API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class SelectTenantRequest(BaseModel):
    ticket: str = Field(min_length=16, max_length=200)
    tenant_id: int


class SwitchTenantRequest(BaseModel):
    tenant_id: int


class TenantCreateRequest(BaseModel):
    code: str = Field(
        min_length=2,
        max_length=32,
        pattern=r"^[a-z][a-z0-9_-]{1,31}$",
    )
    name: str = Field(min_length=1, max_length=100)
    short_name: str | None = Field(default=None, max_length=50)
    tenant_type: Literal["group", "company"] = "company"
    parent_tenant_id: int | None = None
    domain: str | None = Field(default=None, max_length=200)
    logo_url: str | None = Field(default=None, max_length=1000)
    locale: str = Field(default="zh-CN", max_length=16)
    time_zone: str = Field(default="Asia/Shanghai", max_length=64)
    max_user_count: int | None = Field(default=None, ge=1)
    expire_at: datetime | None = None
    status: Literal["active", "suspended", "closed"] = "active"
    remark: str | None = Field(default=None, max_length=500)


class TenantUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    short_name: str | None = Field(default=None, max_length=50)
    tenant_type: Literal["group", "company"] | None = None
    parent_tenant_id: int | None = None
    domain: str | None = Field(default=None, max_length=200)
    logo_url: str | None = Field(default=None, max_length=1000)
    locale: str | None = Field(default=None, max_length=16)
    time_zone: str | None = Field(default=None, max_length=64)
    max_user_count: int | None = Field(default=None, ge=1)
    expire_at: datetime | None = None
    status: Literal["active", "suspended", "closed"] | None = None
    remark: str | None = Field(default=None, max_length=500)


class TenantMemberItem(BaseModel):
    user_id: int
    membership_type: Literal[
        "guest", "employee", "supplier", "service"
    ] = "employee"
    is_default: bool = False


class TenantMembersUpdateRequest(BaseModel):
    members: list[TenantMemberItem] = Field(default_factory=list)


class OrgCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    parent_id: int | None = None
    org_type: Literal["group", "company", "department", "team"] = "department"
    sort_order: int = 0
    status: Literal["enabled", "disabled"] = "enabled"


class OrgUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_id: int | None = None
    org_type: Literal["group", "company", "department", "team"] | None = None
    sort_order: int | None = None
    status: Literal["enabled", "disabled"] | None = None


class UserOrgAssignRequest(BaseModel):
    org_ids: list[int] = Field(default_factory=list)
    primary_org_id: int | None = None


class RoleDataScopeItem(BaseModel):
    resource_code: str = Field(default="*", min_length=1, max_length=128)
    scope_type: Literal[
        "self", "department", "department_tree", "tenant", "all"
    ] = "self"
    field_mask: dict[str, Any] = Field(default_factory=dict)


class RoleDataScopesUpdateRequest(BaseModel):
    scopes: list[RoleDataScopeItem] = Field(default_factory=list)


class UserDataScopeItem(BaseModel):
    resource_code: str = Field(default="*", min_length=1, max_length=128)
    scope_type: Literal[
        "self", "department", "department_tree", "custom", "tenant", "all"
    ] = "self"
    org_ids: list[int] = Field(default_factory=list)
    include_self: bool = False
    effect: Literal["allow", "deny"] = "allow"
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    field_mask: dict[str, Any] = Field(default_factory=dict)


class UserDataScopesUpdateRequest(BaseModel):
    scopes: list[UserDataScopeItem] = Field(default_factory=list)


class ObjectGrantCreateRequest(BaseModel):
    resource_code: str = Field(min_length=1, max_length=128)
    object_id: str = Field(min_length=1, max_length=256)
    subject_type: Literal["user", "role"]
    subject_id: int = Field(gt=0)
    action_code: str = Field(min_length=1, max_length=64)
    effect: Literal["allow", "deny"] = "allow"
    effective_from: datetime | None = None
    effective_to: datetime | None = None


class ObjectPermissionCheck(BaseModel):
    object_id: str = Field(min_length=1, max_length=256)
    action_code: str = Field(min_length=1, max_length=64)


class ObjectPermissionsBatchRequest(BaseModel):
    resource_code: str = Field(min_length=1, max_length=128)
    checks: list[ObjectPermissionCheck] = Field(min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | str | None = Field(default=None, max_length=200)
    avatar_url: str | None = Field(default=None, max_length=1000)


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=1, max_length=200)
    display_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | str | None = Field(default=None, max_length=200)
    status: Literal["active", "disabled", "locked", "closed"] = "active"
    membership_type: Literal["employee", "supplier"] = "employee"
    role_ids: list[int] = Field(default_factory=list)


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | str | None = Field(default=None, max_length=200)
    status: Literal["active", "disabled", "locked", "closed"] | None = None
    password: str | None = Field(default=None, min_length=1, max_length=200)


class RoleIdsRequest(BaseModel):
    role_ids: list[int] = Field(default_factory=list)


class IamRoleIdsRequest(BaseModel):
    iam_role_ids: list[int] = Field(default_factory=list)


class RoleInheritRequest(BaseModel):
    inherits_role_ids: list[int] = Field(default_factory=list)


class AccountUpgradeRequestCreate(BaseModel):
    requested_membership_type: Literal["employee", "supplier"]
    reason: str | None = Field(default=None, max_length=500)


class AccountUpgradeDecision(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)


class RoleCreateRequest(BaseModel):
    role_code: str = Field(min_length=1, max_length=64)
    role_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    role_type: Literal["system", "business", "custom", "app"] = "custom"
    scope_level: Literal["platform", "tenant", "org"] = "tenant"


class RoleUpdateRequest(BaseModel):
    role_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    status: Literal["enabled", "disabled"] | None = None


class PermissionIdsRequest(BaseModel):
    permission_ids: list[int] = Field(default_factory=list)


class PermissionImportRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2_000_000)
    format: Literal["auto", "json", "csv"] = "auto"
    dry_run: bool = True


class PermissionImportDecision(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)


class PermissionImportExemptionGrant(BaseModel):
    user_id: int
    app_code: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z0-9_-]{0,63}$",
    )
    duration_value: int = Field(ge=1, le=120)
    duration_unit: Literal["hour", "day", "month", "year"] = "day"
    reason: str | None = Field(default=None, max_length=500)


class InternalAuthzRequest(BaseModel):
    user_id: int
    tenant_id: int
    permission: str


class UserView(BaseModel):
    id: int
    uid: int
    legacy_user_id: int | None = None
    username: str
    display_name: str | None = None
    email: str | None = None
    avatar_url: str | None = None
    status: str
    user_type: str
    membership_type: str | None = None
    roles: list[dict] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None

