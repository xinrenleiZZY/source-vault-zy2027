"""
应用相关 + JWT 认证响应的 Pydantic schema。

JWT LoginResponse Token 相关 schema 放在本文件，
避免在 routers/auth.py 中循环依赖。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, List, Literal

from pydantic import BaseModel, ConfigDict, Field, AnyHttpUrl


# =================== JWT / Login ===================

class Token(BaseModel):
    """JWT 登录响应"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="token 有效秒数")


class LoginResponse(Token):
    """登录响应：携带 JWT + 当前用户简要信息 + 可选 SSO code"""
    user: "LoginUserInfo"
    sso_code: Optional[str] = None  # 有 redirect 参数时生成，用于外部应用回跳
    password_needs_update: bool = False
    requires_tenant_selection: bool = False
    tenant_ticket: Optional[str] = None
    tenants: List[dict] = []


class LoginUserInfo(BaseModel):
    """登录返回的用户简要信息"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    roles: List[str] = []  # 字符串角色名列表


class TokenData(BaseModel):
    """解析 JWT 得到的数据（内部使用）"""
    sub: Optional[str] = None          # username
    user_id: Optional[int] = None
    roles: List[str] = []
    avatar_url: Optional[str] = None
    exp: Optional[int] = None


# =================== App ===================

# ============== 请求 ==============

class AppCreate(BaseModel):
    app_code: str = Field(
        ...,
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_-]{0,63}$",
        description="第三方应用稳定编码，同时作为权限点命名空间",
    )
    name: str = Field(..., min_length=1, max_length=100)
    url: str = Field(..., min_length=1, max_length=500, description="应用访问 URL，例如 http://192.168.0.193:8080")
    icon: str = Field("📦", max_length=500)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=50)
    health_check_url: Optional[str] = Field(None, max_length=500)
    health_check_enabled: bool = True
    open_mode: Literal["new_tab", "self", "embedded"] = "new_tab"
    sort_order: int = 0
    enabled: bool = True
    role_ids: Optional[List[int]] = Field(default=None, description="旧 roles.id 兼容字段")
    iam_role_ids: Optional[List[int]] = Field(default=None, description="IAM 角色 ID")


class AppUpdate(BaseModel):
    app_code: Optional[str] = Field(
        None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_-]{0,63}$",
    )
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    url: Optional[str] = Field(None, min_length=1, max_length=500)
    icon: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=50)
    health_check_url: Optional[str] = Field(None, max_length=500)
    health_check_enabled: Optional[bool] = None
    open_mode: Optional[Literal["new_tab", "self", "embedded"]] = None
    sort_order: Optional[int] = None
    enabled: Optional[bool] = None


class AppRolesUpdate(BaseModel):
    """设置应用可见角色"""
    role_ids: List[int] = Field(default_factory=list)
    iam_role_ids: Optional[List[int]] = None


# ============== 响应 ==============

class RoleBriefForApp(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    role_code: str | None = None


class AppResponse(BaseModel):
    """应用列表 / 详情响应"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    owner_tenant_id: int
    owner_tenant_name: Optional[str] = None
    access_scope: Literal["owned", "shared"] = "owned"
    app_code: Optional[str] = None
    name: str
    url: str
    icon: str
    description: Optional[str] = None
    category: Optional[str] = None
    health_check_url: Optional[str] = None
    health_check_enabled: bool = True
    health_status: str = "unknown"
    health_latency_ms: Optional[int] = None
    health_http_status: Optional[int] = None
    health_checked_at: Optional[str] = None
    health_error: Optional[str] = None
    last_accessed_at: Optional[datetime] = None
    open_mode: str
    sort_order: int
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AppWithRolesResponse(AppResponse):
    """应用详情 + 可见角色列表（管理端用）"""
    roles: List[RoleBriefForApp] = []
    iam_role_ids: List[int] = []
    legacy_role_ids: List[int] = []


# 因为 LoginResponse 引用 LoginUserInfo，需要 rebuild
LoginResponse.model_rebuild()
