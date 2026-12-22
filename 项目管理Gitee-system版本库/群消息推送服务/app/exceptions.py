"""领域异常与错误码（CR-5.4 / CR-5.5）。

约定：
- 只有边界层（clients / handlers）捕获第三方异常并转成本模块的领域异常；
- 每个异常带稳定的 `code`，错误码是对外契约的一部分；
- 异常消息 MUST NOT 携带凭据、token、完整请求体。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Optional


class ErrorCode(StrEnum):
    """对外可见的稳定错误码。"""

    OK = "OK"
    BAD_REQUEST = "BAD_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    NOT_FOUND = "NOT_FOUND"
    UPSTREAM_REJECTED = "UPSTREAM_REJECTED"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    INTERNAL = "INTERNAL"


class AppError(RuntimeError):
    """项目内所有异常的基类。"""

    code: ErrorCode = ErrorCode.INTERNAL
    status_code: int = 500

    def __init__(
        self,
        message: str,
        *,
        code: Optional[ErrorCode] = None,
        status_code: Optional[int] = None,
    ):
        super().__init__(message)
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code

    def to_dict(self) -> dict[str, Any]:
        return {"code": str(self.code), "message": str(self)}


class ConfigError(AppError):
    """配置缺失或非法（对外只暴露字段名，不回显取值）。"""

    code = ErrorCode.INTERNAL
    status_code = 500


class ServiceError(AppError):
    """可直接映射成 HTTP 4xx 的业务异常。"""

    code = ErrorCode.BAD_REQUEST
    status_code = 400


class UpstreamError(AppError):
    """外部系统（飞书等）交互失败。"""

    code = ErrorCode.UPSTREAM_UNAVAILABLE
    status_code = 502


class FeishuError(UpstreamError):
    """飞书接口返回失败或调用异常，携带飞书返回的（已截断的）原始信息。"""

    def __init__(
        self,
        message: str,
        *,
        code: Optional[int] = None,
        payload: Any = None,
        upstream_code: Optional[int] = None,
        status_code: Optional[int] = None,
    ):
        super().__init__(message, status_code=status_code)
        # 兼容旧字段名 `code`（此前表示飞书返回码）
        self.feishu_code = code
        self.upstream_code = upstream_code if upstream_code is not None else code
        self.payload = payload
