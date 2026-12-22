"""
共享安全模块：密码哈希、JWT 签发/解析、FastAPI 依赖（get_current_user / require_admin）。
"""
from __future__ import annotations

import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.dependencies import get_principal
from app.iam.legacy import load_legacy_user
from app.iam.sso_code import issue_sso_code, take_sso_code
from app.iam.service import Principal, permission_matches
from app.models.user import User


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------
# 支持 bcrypt（主要）+ 将来迁移，deprecated="auto" 会在旧算法校验后自动升级
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


# ---------------------------------------------------------------------------
# JWT settings (from env)
# ---------------------------------------------------------------------------
JWT_SECRET: str = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
try:
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
except ValueError:
    JWT_EXPIRE_MINUTES = 480

# 外部应用会直接使用 JWT 中的头像 URL，因此相对路径必须补全为门户公网地址。
# 例如：/static/avatars/xxx.png
#    → http://192.168.40.194:6681/static/avatars/xxx.png
PORTAL_PUBLIC_BASE_URL: str = (
    os.getenv("PORTAL_PUBLIC_BASE_URL", "").strip()
    or f"http://{os.getenv('PORTAL_HOST', 'localhost')}:{os.getenv('PORTAL_API_PORT', '6681')}"
).rstrip("/")

# OAuth2 scheme: token 来自 Authorization: Bearer <token>
# auto_error=False 让我们可以在依赖中自定义错误信息
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/iam/auth/login", auto_error=False)


# ---------------------------------------------------------------------------
# JWT create / decode
# ---------------------------------------------------------------------------
def resolve_avatar_url(avatar_url: Optional[str]) -> Optional[str]:
    """返回可跨系统直接访问的头像绝对 URL。"""
    from app.services.object_storage import public_asset_url

    if not avatar_url:
        return None
    if avatar_url.startswith(("http://", "https://")):
        return avatar_url
    if remote_url := public_asset_url(avatar_url):
        return remote_url
    return f"{PORTAL_PUBLIC_BASE_URL}/{avatar_url.lstrip('/')}"


def create_access_token(
    subject: str,
    user_id: int,
    roles: list[str],
    expires_delta: Optional[timedelta] = None,
    avatar_url: Optional[str] = None,
) -> tuple[str, int]:
    """返回 (jwt_token, expires_in_seconds)"""
    expire_min = expires_delta.total_seconds() / 60 if expires_delta else JWT_EXPIRE_MINUTES
    expire = datetime.now(timezone.utc) + timedelta(minutes=expire_min)
    to_encode = {
        "sub": subject,
        "user_id": user_id,
        "roles": roles,
        "avatar_url": resolve_avatar_url(avatar_url),
        "exp": expire,
    }
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    expires_in = int((expire - datetime.now(timezone.utc)).total_seconds())
    return encoded_jwt, max(expires_in, 0)


def decode_access_token(token: str) -> Optional[dict]:
    """解码 JWT，失败返回 None。"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except JWTError:
        return None


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------
async def get_current_user(
    request: Request,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的认证凭据，请重新登录",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if principal.must_change_password and request.url.path not in {
        "/api/auth/me",
        "/api/auth/change-password",
        "/api/auth/logout",
        "/api/portal/password-change-context",
        "/api/v1/iam/auth/me",
        "/api/v1/iam/auth/change-password",
        "/api/v1/iam/auth/logout",
        "/api/v1/iam/auth/logout-all",
        "/api/v1/iam/auth/refresh",
    }:
        raise HTTPException(status.HTTP_428_PRECONDITION_REQUIRED, "必须先修改初始密码")
    try:
        user = await load_legacy_user(db, principal)
        return user
    except ValueError as exc:
        raise credentials_exception from exc


def _has_legacy_permission(user: User, *codes: str) -> bool:
    permissions = getattr(user, "iam_permissions", frozenset()) or frozenset()
    if "*" in permissions:
        return True
    return any(code in permissions for code in codes)


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """要求当前用户拥有全局管理权限。"""
    if "*" not in (getattr(current_user, "iam_permissions", frozenset()) or frozenset()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return current_user


async def require_admin_or_gm(current_user: User = Depends(get_current_user)) -> User:
    """兼容旧路由的管理能力判断，实际以权限点为准。"""
    if not _has_legacy_permission(
        current_user,
        "portal:app:manage",
        "portal:vm:manage",
        "portal:analytics:read",
        "iam:role:read",
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足",
        )
    return current_user


def require_iam_permission(code: str):
    """Permission dependency for legacy routers that return the User model."""

    async def dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        permissions = getattr(current_user, "iam_permissions", frozenset()) or frozenset()
        if not any(permission_matches(item, code) for item in permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：需要 {code}",
            )
        return current_user

    return dependency


def require_any_iam_permission(*codes: str):
    """Permission dependency allowing any one of the provided permission codes."""

    async def dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        permissions = getattr(current_user, "iam_permissions", frozenset()) or frozenset()
        if not any(
            permission_matches(item, code)
            for item in permissions
            for code in codes
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：需要 {' 或 '.join(codes)}",
            )
        return current_user

    return dependency


# ---------------------------------------------------------------------------
# SSO 一次性授权 code（用于外部应用接入 JWT 单点登录）
# ---------------------------------------------------------------------------
async def create_sso_code(user: User, access_token: str) -> str:
    """为已登录用户生成一次性 SSO code，返回 code 字符串。"""
    return await issue_sso_code({
        "user_id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "roles": list(getattr(user, "iam_current_roles", ()) or ()),
        "avatar_url": resolve_avatar_url(user.avatar_url),
        "token": access_token,
    })


async def consume_sso_code(code: str) -> Optional[dict]:
    """消费一次性 SSO code，返回 {access_token, user_id, username, display_name, roles}。
    code 不存在/过期/已使用 → 返回 None。"""
    data = await take_sso_code(code)
    if data is None:
        return None
    return {
        "access_token": data["token"],
        "user_id": data["user_id"],
        "username": data["username"],
        "display_name": data["display_name"],
        "roles": data["roles"],
        "avatar_url": data.get("avatar_url"),
    }
