"""日志与 run_id。

CR-7：禁止 print 输出业务信息；每次运行必须能按 `run_id` 串起全部日志与产出。
"""

from __future__ import annotations

import contextvars
import logging
import logging.handlers
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

_run_id: contextvars.ContextVar[str] = contextvars.ContextVar("run_id", default="-")

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] [run_id=%(run_id)s] %(message)s"


def new_run_id() -> str:
    """生成一次运行的标识（请求 / 导入批次 / 推送批次各一个）。"""
    return uuid.uuid4().hex[:16]


def set_run_id(value: str | None = None) -> str:
    """设置当前上下文 run_id，返回最终生效值。"""
    resolved = value or new_run_id()
    _run_id.set(resolved)
    return resolved


def get_run_id() -> str:
    return _run_id.get()


class _RunIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = get_run_id()
        return True


@dataclass(frozen=True)
class LoggingConfig:
    """日志配置对象（参数超过 5 个用对象承载，CR-4）。"""

    level: str = "INFO"
    log_dir: Path | None = None
    max_bytes: int = 5 * 1024 * 1024
    backup_count: int = 5
    to_file: bool = True
    file_name: str = "server.log"


def configure_logging(config: LoggingConfig | None = None) -> logging.Logger:
    """配置根日志器：控制台 + 轮转文件（同一份格式、同一份 run_id）。"""
    resolved = config or LoggingConfig()
    root = logging.getLogger()
    root.setLevel(resolved.level.upper())
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(LOG_FORMAT)
    run_id_filter = _RunIdFilter()

    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(formatter)
    stream.addFilter(run_id_filter)
    root.addHandler(stream)

    if resolved.to_file and resolved.log_dir is not None:
        resolved.log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            resolved.log_dir / resolved.file_name,
            maxBytes=resolved.max_bytes,
            backupCount=resolved.backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(run_id_filter)
        root.addHandler(file_handler)

    return root


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


__all__ = [
    "LOG_FORMAT",
    "LoggingConfig",
    "configure_logging",
    "get_logger",
    "get_run_id",
    "new_run_id",
    "set_run_id",
]
