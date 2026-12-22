"""领域异常与错误码。

错误码是对外契约的一部分（CR-5.4）：调用方按 `code` 判定，不解析 `message` 文案。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """对外错误码。"""

    OK = "OK"
    INVALID_INPUT = "INVALID_INPUT"
    UNAUTHORIZED = "UNAUTHORIZED"
    RATE_LIMITED = "RATE_LIMITED"
    ALL_RECORDS_REJECTED = "ALL_RECORDS_REJECTED"
    DUPLICATE_PUSH = "DUPLICATE_PUSH"
    SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
    STORAGE_ERROR = "STORAGE_ERROR"
    UPSTREAM_REJECTED = "UPSTREAM_REJECTED"
    UPSTREAM_FAILED = "UPSTREAM_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class LogisticsError(Exception):
    """所有领域异常的基类。

    对外只暴露 `code` + `message`（中文、面向使用者）+ `details`；堆栈只进日志。
    """

    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    http_status: int = 500

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details or {}

    def to_payload(self) -> dict[str, Any]:
        return {"code": str(self.code), "message": self.message, "details": self.details}


class InvalidInputError(LogisticsError):
    code = ErrorCode.INVALID_INPUT
    http_status = 400


class UnauthorizedError(LogisticsError):
    code = ErrorCode.UNAUTHORIZED
    http_status = 401


class RateLimitedError(LogisticsError):
    code = ErrorCode.RATE_LIMITED
    http_status = 429


class AllRecordsRejectedError(LogisticsError):
    """整批记录都被拒绝——必须让调用方看到失败，禁止报成功（CR-5.6 / N-7）。"""

    code = ErrorCode.ALL_RECORDS_REJECTED
    http_status = 422


class SchemaMismatchError(LogisticsError):
    code = ErrorCode.SCHEMA_MISMATCH
    http_status = 503


class StorageError(LogisticsError):
    code = ErrorCode.STORAGE_ERROR
    http_status = 503


class UpstreamRejectedError(LogisticsError):
    """上游 4xx：不可重试。"""

    code = ErrorCode.UPSTREAM_REJECTED
    http_status = 502


class UpstreamFailedError(LogisticsError):
    """上游超时/5xx：已按策略重试后仍失败。"""

    code = ErrorCode.UPSTREAM_FAILED
    http_status = 502
