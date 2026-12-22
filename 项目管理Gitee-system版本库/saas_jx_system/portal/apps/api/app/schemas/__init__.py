"""
统一导出 schemas，便于：
    from app.schemas import UserCreate, LoginResponse, ...
"""
from app.schemas.user import (
    LoginRequest,
    UserCreate,
    UserUpdate,
    UserResponse,
    UserWithRoles,
    UserRolesUpdate,
    RoleNameOnly,
    MeResponse,
    ChangePasswordRequest,
)
from app.schemas.role import (
    RoleCreate,
    RoleUpdate,
    RoleResponse,
    RoleWithAppsResponse,
    RoleWithUsersResponse,
)
from app.schemas.app import (
    Token,
    TokenData,
    LoginResponse,
    LoginUserInfo,
    AppCreate,
    AppUpdate,
    AppResponse,
    AppWithRolesResponse,
    AppRolesUpdate,
    RoleBriefForApp,
)

__all__ = [
    # user
    "LoginRequest",
    "UserCreate",
    "UserUpdate",
    "UserResponse",
    "UserWithRoles",
    "UserRolesUpdate",
    "RoleNameOnly",
    "MeResponse",
    "ChangePasswordRequest",
    # role
    "RoleCreate",
    "RoleUpdate",
    "RoleResponse",
    "RoleWithAppsResponse",
    "RoleWithUsersResponse",
    # app + auth token
    "Token",
    "TokenData",
    "LoginResponse",
    "LoginUserInfo",
    "AppCreate",
    "AppUpdate",
    "AppResponse",
    "AppWithRolesResponse",
    "AppRolesUpdate",
    "RoleBriefForApp",
]
