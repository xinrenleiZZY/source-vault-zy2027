"""接口令牌校验（SR-3）。

- 默认拒绝：配置了 `API_TOKEN` 就必须提供，未配置才放行；
- 常量时间比较，禁止用 `==`；
- 校验失败只返回通用 401，不暴露期望值。
"""

from __future__ import annotations

import hmac
from typing import Optional

from fastapi import Header, HTTPException

from app.config import settings


def guard_token(token: Optional[str]) -> None:
    expected = settings.api_token.get_secret_value()
    if not expected:
        return
    provided = str(token or "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="X-API-Token 无效")


async def require_token(
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> None:
    """作为 FastAPI 依赖使用：`dependencies=[Depends(require_token)]`。"""
    guard_token(x_api_token)


__all__ = ["guard_token", "require_token"]
