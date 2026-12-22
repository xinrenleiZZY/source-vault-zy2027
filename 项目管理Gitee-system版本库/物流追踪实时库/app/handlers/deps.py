"""入口层公共件：组合根取用、统一响应信封、令牌守卫。"""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import Header, Request

from app.bootstrap import Container
from app.constants import AUTH_MODE_OPEN
from app.exceptions import ErrorCode, UnauthorizedError


def get_container(request: Request) -> Container:
    container = getattr(request.app.state, "container", None)
    if container is None:  # pragma: no cover - 正常启动路径一定已装配
        raise RuntimeError("应用容器未初始化")
    return container  # type: ignore[no-any-return]


def envelope(
    data: Any = None,
    *,
    code: int = 0,
    message: str = "ok",
    error_code: ErrorCode = ErrorCode.OK,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """统一响应信封。

    `code` 保持 0=成功 / 非 0=失败的既有约定（老调用方兼容），
    同时给出机器可读的 `error_code`（错误码是对外契约，CR-5.4）。
    """
    return {
        "code": code,
        "error_code": str(error_code),
        "message": message,
        "data": data,
        "meta": meta or {},
    }


def _verify(header_value: str | None, token: str, name: str, *, mode: str) -> None:
    if mode == AUTH_MODE_OPEN:
        # 显式降级：接口临时开放（配置层已校验，且启动日志、/readyz、/metrics 都会标注）
        return
    if not token:
        return
    candidate = (header_value or "").strip()
    # 常量时间比较，避免计时侧信道（SR-3）
    if not candidate or not hmac.compare_digest(candidate, token):
        raise UnauthorizedError(f"{name}无效或缺失")


def api_token_guard(
    request: Request,
    x_api_token: Annotated[str | None, Header(alias="X-API-Token")] = None,
) -> None:
    settings = get_container(request).settings
    _verify(x_api_token, settings.api_token_value, "API Token", mode=settings.auth_mode)


def push_token_guard(
    request: Request,
    x_push_token: Annotated[str | None, Header(alias="X-Push-Token")] = None,
) -> None:
    settings = get_container(request).settings
    _verify(x_push_token, settings.push_token_value, "推送令牌", mode=settings.auth_mode)


__all__ = ["api_token_guard", "envelope", "get_container", "push_token_guard"]
