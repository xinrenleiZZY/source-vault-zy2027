"""日志门面：统一走平台 `ctx.log`，本地跑时退回标准 `logging`。

禁止 `print`：平台侧只认 `ToolContext.log(message, level=..., detail=...)`，
本地/测试侧走 `logging`，两条路径输出格式保持一致（`消息 | k=v`）。
"""

from __future__ import annotations

import logging
import sys
from typing import Any, Mapping, Protocol, runtime_checkable

__all__ = [
    "ContextLogger",
    "NullLogger",
    "StdLogger",
    "TaskLogger",
    "ensure_utf8_console",
    "make_logger",
]

_DEFAULT_LOGGER_NAME = "product_category_v3"
# 与平台 `ToolContext.log(level=...)` 接受的取值保持一致。
_LEVEL_DEBUG = "debug"
_LEVEL_INFO = "info"
_LEVEL_WARNING = "warning"
_LEVEL_ERROR = "error"
_LEVEL_NUMBERS: Mapping[str, int] = {
    _LEVEL_DEBUG: logging.DEBUG,
    _LEVEL_INFO: logging.INFO,
    _LEVEL_WARNING: logging.WARNING,
    _LEVEL_ERROR: logging.ERROR,
}
_STD_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_DATE_FORMAT = "%H:%M:%S"


def _format_fields(fields: Mapping[str, Any]) -> str:
    """把结构化字段拼成稳定的 `k=v k2=v2` 文本（按 key 排序，换行压成空格）。

    Args:
        fields: 附加字段。

    Returns:
        拼接后的文本；无字段时返回空串。
    """
    if not fields:
        return ""
    parts: list[str] = []
    for key in sorted(fields):
        text = str(fields[key]).replace("\r", " ").replace("\n", " ")
        parts.append(f"{key}={text}")
    return " ".join(parts)


def _compose(message: str, fields: Mapping[str, Any]) -> str:
    """拼出最终一行日志文本。

    Args:
        message: 主消息。
        fields: 附加字段。

    Returns:
        `消息 | k=v` 形式的单行文本；无字段时只有消息。
    """
    head = message.replace("\r", " ").replace("\n", " ")
    tail = _format_fields(fields)
    return f"{head} | {tail}" if tail else head


@runtime_checkable
class TaskLogger(Protocol):
    """任务日志接口（四个级别，字段以关键字传入）。"""

    def debug(self, message: str, **fields: Any) -> None:
        """记录调试日志。"""
        ...

    def info(self, message: str, **fields: Any) -> None:
        """记录一般信息。"""
        ...

    def warning(self, message: str, **fields: Any) -> None:
        """记录告警。"""
        ...

    def error(self, message: str, **fields: Any) -> None:
        """记录错误。"""
        ...


class ContextLogger:
    """把日志转给平台 `ToolContext.log`。

    Args:
        ctx: 平台执行的 `ToolContext` 实例，必须提供 `log` 方法。
    """

    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx

    def _emit(self, level: str, message: str, fields: Mapping[str, Any]) -> None:
        """统一出口：同时把字段写进 message 与 detail，便于平台检索。"""
        self._ctx.log(
            _compose(message, fields),
            level=level,
            detail=dict(fields) if fields else None,
        )

    def debug(self, message: str, **fields: Any) -> None:
        """记录调试日志。"""
        self._emit(_LEVEL_DEBUG, message, fields)

    def info(self, message: str, **fields: Any) -> None:
        """记录一般信息。"""
        self._emit(_LEVEL_INFO, message, fields)

    def warning(self, message: str, **fields: Any) -> None:
        """记录告警。"""
        self._emit(_LEVEL_WARNING, message, fields)

    def error(self, message: str, **fields: Any) -> None:
        """记录错误。"""
        self._emit(_LEVEL_ERROR, message, fields)


class StdLogger:
    """本地/测试用日志，落到标准 `logging`（不是 `print`）。

    Args:
        name: logger 名称，默认 `product_category_v3`。
    """

    def __init__(self, name: str = _DEFAULT_LOGGER_NAME) -> None:
        ensure_utf8_console()
        self._logger = logging.getLogger(name)
        if not self._logger.handlers:
            handler = logging.StreamHandler(stream=sys.stderr)
            handler.setFormatter(logging.Formatter(_STD_FORMAT, datefmt=_DATE_FORMAT))
            self._logger.addHandler(handler)
            self._logger.setLevel(logging.INFO)
            self._logger.propagate = False

    def _emit(self, level: str, message: str, fields: Mapping[str, Any]) -> None:
        """把级别与字段换算成 `logging` 调用。"""
        self._logger.log(_LEVEL_NUMBERS[level], "%s", _compose(message, fields))

    def debug(self, message: str, **fields: Any) -> None:
        """记录调试日志。"""
        self._emit(_LEVEL_DEBUG, message, fields)

    def info(self, message: str, **fields: Any) -> None:
        """记录一般信息。"""
        self._emit(_LEVEL_INFO, message, fields)

    def warning(self, message: str, **fields: Any) -> None:
        """记录告警。"""
        self._emit(_LEVEL_WARNING, message, fields)

    def error(self, message: str, **fields: Any) -> None:
        """记录错误。"""
        self._emit(_LEVEL_ERROR, message, fields)


class NullLogger:
    """丢弃全部日志，测试里用来消除噪声。"""

    def debug(self, message: str, **fields: Any) -> None:
        """丢弃调试日志。"""

    def info(self, message: str, **fields: Any) -> None:
        """丢弃一般信息。"""

    def warning(self, message: str, **fields: Any) -> None:
        """丢弃告警。"""

    def error(self, message: str, **fields: Any) -> None:
        """丢弃错误。"""


def make_logger(ctx: Any | None = None, *, name: str = _DEFAULT_LOGGER_NAME) -> TaskLogger:
    """按执行环境选择日志实现。

    有平台上下文（带 `log` 方法）就转给 `ctx.log`，否则退回标准 `logging`。

    Args:
        ctx: 平台 `ToolContext`，本地跑或测试时可传 None。
        name: 标准日志实现使用的 logger 名称。

    Returns:
        可用的日志对象。
    """
    if ctx is not None and callable(getattr(ctx, "log", None)):
        return ContextLogger(ctx)
    return StdLogger(name)


def ensure_utf8_console() -> None:
    """把标准输出/错误切到 UTF-8，避免 Windows 控制台因中文/表情抛编码错。

    只处理提供了 `reconfigure` 的流；重定向到不支持重配置的对象时静默跳过。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
