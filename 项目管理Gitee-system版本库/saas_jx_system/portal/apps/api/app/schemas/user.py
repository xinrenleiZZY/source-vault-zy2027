"""
用户相关的 Pydantic schema（请求 / 响应）。

全部使用 Pydantic v2 的 model_config ConfigDict 形式，
from_attributes = True 支持直接用 ORM 对象构造响应。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional, List

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.validation import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    normalize_username,
    password_error,
    username_error,
)


# ============== 请求 ==============

class LoginRequest(BaseModel):
    """登录请求体"""
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    """用户自主注册请求"""
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(
        ...,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )
    display_name: Optional[str] = Field(None, max_length=100)
    tenant_code: Optional[str] = Field(None, max_length=32)

    @field_validator("username")
    @classmethod
    def validate_new_username(cls, value: str) -> str:
        username = normalize_username(value)
        if error := username_error(username):
            raise ValueError(error)
        return username

    @field_validator("password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        if error := password_error(value):
            raise ValueError(error)
        return value


class UserCreate(BaseModel):
    """创建用户请求（admin 用）"""
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(
        ...,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )
    display_name: Optional[str] = Field(None, max_length=100)
    email: Optional[EmailStr | str] = Field(None, max_length=200)
    enabled: bool = True
    role_ids: Optional[List[int]] = Field(
        default=None,
        description="兼容字段；有 iam_role_ids 时忽略",
    )
    iam_role_ids: Optional[List[int]] = Field(
        default=None,
        description="初始分配的 IAM 角色 ID 列表",
    )

    @field_validator("username")
    @classmethod
    def validate_new_username(cls, value: str) -> str:
        username = normalize_username(value)
        if error := username_error(username):
            raise ValueError(error)
        return username

    @field_validator("password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        if error := password_error(value):
            raise ValueError(error)
        return value


class UserUpdate(BaseModel):
    """修改用户请求（admin 用，所有字段可选）"""
    display_name: Optional[str] = Field(None, max_length=100)
    email: Optional[EmailStr | str] = Field(None, max_length=200)
    enabled: Optional[bool] = None
    # 重置密码（不传则不改）
    password: Optional[str] = Field(
        None,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and (error := password_error(value)):
            raise ValueError(error)
        return value


class UserRolesUpdate(BaseModel):
    """设置用户角色"""
    role_ids: List[int] = Field(default_factory=list)
    iam_role_ids: Optional[List[int]] = None

    @field_validator("role_ids", "iam_role_ids")
    @classmethod
    def no_duplicates(cls, v: Optional[List[int]]) -> Optional[List[int]]:
        if v is not None and len(v) != len(set(v)):
            raise ValueError("角色 ID 不能有重复值")
        return v


class ChangePasswordRequest(BaseModel):
    """当前用户自己修改密码"""
    old_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(
        ...,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        if error := password_error(value):
            raise ValueError(error)
        return value


class ForgotPasswordLookupRequest(BaseModel):
    """查询账号可用密码找回渠道。"""
    username: str = Field(..., min_length=2, max_length=50)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        username = normalize_username(value)
        if error := username_error(username):
            raise ValueError(error)
        return username


class ForgotPasswordSendRequest(ForgotPasswordLookupRequest):
    """向指定已绑定渠道发送验证码。"""
    channel: Literal["email", "feishu"]


class ForgotPasswordResetRequest(ForgotPasswordSendRequest):
    """验证验证码并设置新密码。"""
    code: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(
        ...,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        if error := password_error(value):
            raise ValueError(error)
        return value


# ============== 响应 ==============

class RoleNameOnly(BaseModel):
    """轻量角色信息（嵌入 User 响应）"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    role_code: Optional[str] = None
    is_system: bool = False


class UserResponse(BaseModel):
    """用户列表 / 详情响应（不包含密码）"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name: Optional[str] = None
    email: Optional[str] = None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class UserWithRoles(UserResponse):
    """带角色的用户详情"""
    uid: int
    roles: List[RoleNameOnly] = []
    user_type: str = "person"
    membership_type: Optional[str] = None


class MeResponse(BaseModel):
    """GET /api/auth/me 返回当前登录用户信息 + 角色名 + 应用访问权"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name: Optional[str] = None
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    roles: List[str] = []  # 角色名称字符串列表
    permissions: List[str] = []
    tenant_id: Optional[int] = None
    tenant_code: Optional[str] = None
    membership_type: Optional[str] = None
