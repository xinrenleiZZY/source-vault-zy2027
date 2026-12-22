"""FastAPI dependencies for IAM authentication and authorization."""
from __future__ import annotations

import secrets
from collections.abc import Callable

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, set_tenant_context
from app.iam.service import IAMError, Principal, resolve_principal_from_access
from app.iam.settings import get_settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/iam/auth/login", auto_error=False)


async def get_principal(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> Principal:
    if not token:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "未登录或登录已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        principal = await resolve_principal_from_access(db, token)
        await set_tenant_context(db, principal.tenant_id)
        request.state.iam_principal = principal
        return principal
    except IAMError as exc:
        raise HTTPException(
            exc.status_code,
            exc.detail,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_permission(code: str) -> Callable:
    async def dependency(
        request: Request,
        principal: Principal = Depends(get_principal),
    ) -> Principal:
        if principal.must_change_password:
            allowed = {
                "/api/v1/iam/auth/me",
                "/api/v1/iam/auth/change-password",
                "/api/v1/iam/auth/logout",
                "/api/v1/iam/auth/logout-all",
                "/api/v1/iam/auth/refresh",
                "/api/portal/password-change-context",
            }
            if request.url.path not in allowed:
                raise HTTPException(
                    status.HTTP_428_PRECONDITION_REQUIRED,
                    "必须先修改初始密码",
                )
        if not principal.has_permission(code) and not principal.is_platform_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "权限不足")
        return principal

    return dependency


async def require_internal_token(
    x_internal_token: str | None = Header(None, alias="X-Internal-Token"),
) -> None:
    expected = get_settings().internal_token
    if not expected:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if not x_internal_token or not secrets.compare_digest(x_internal_token, expected):
        raise HTTPException(status.HTTP_404_NOT_FOUND)

