"""请求上下文：把当前门户 JWT 透传给下游 yy021 等需要双层鉴权的接口。"""
from __future__ import annotations

from contextvars import ContextVar

_PORTAL_AUTHORIZATION: ContextVar[str] = ContextVar(
    "portal_authorization", default=""
)


def set_portal_authorization(value: str | None) -> None:
    _PORTAL_AUTHORIZATION.set((value or "").strip())


def get_portal_authorization() -> str:
    return _PORTAL_AUTHORIZATION.get()
