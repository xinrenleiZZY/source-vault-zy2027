"""日志与控制台输出（生产代码禁 `print`）。

约定：
- 文件日志落 `<log_dir>/<task>_<时间戳>.log`，UTF-8；
- stderr 只在有控制台时挂 handler，且**必须判 None**
  （pythonw / 无控制台下 `sys.stderr is None`，直接 write 会抛 AttributeError）。
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from typing import Any

from jxspace_storage import ObjectPath, append_text

LOG_STAMP_FORMAT = "%Y%m%d_%H%M%S"
LOG_FILE_TEMPLATE = "{task}_{stamp}.log"
LOGGER_FORMAT = "%(asctime)s %(levelname)s %(message)s"
TIME_FORMAT = "%H:%M:%S"


def configure_console() -> None:
    """把控制台切到 UTF-8。

    中文 Windows 默认 GBK，日志里的 emoji / 生僻字会抛 `UnicodeEncodeError`。
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


def build_log_path(log_dir: Any, task: str, now: datetime | None = None) -> Any:
    """给出本次运行的日志文件路径。

    Args:
        log_dir: 日志目录（会自动创建）。
        task: 任务名（如 `check`）。
        now: 时间基准，默认取当前时间。

    Returns:
        日志文件路径。
    """
    stamp = (now or datetime.now()).strftime(LOG_STAMP_FORMAT)
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / LOG_FILE_TEMPLATE.format(task=task, stamp=stamp)


def setup_logger(
    name: str, log_dir: Any, task: str, level: str = "INFO"
) -> logging.Logger:
    """配置并返回 logger（文件 + stderr）。

    Args:
        name: logger 名（一般用任务名）。
        log_dir: 日志目录。
        task: 任务名，用于文件名。
        level: 日志级别名。

    Returns:
        已挂好 handler 的 logger。
    """
    logger = logging.getLogger(name)
    logger.setLevel(level.upper())
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(LOGGER_FORMAT, TIME_FORMAT)
    log_path = build_log_path(log_dir, task)
    if isinstance(log_path, ObjectPath):
        file_handler = _DatabaseLogHandler(log_path)
    else:
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)
    return logger


class _DatabaseLogHandler(logging.Handler):
    """Append formatted log records to one PostgreSQL storage object."""

    def __init__(self, path: ObjectPath) -> None:
        super().__init__()
        self.path = path

    def emit(self, record: logging.LogRecord) -> None:
        try:
            append_text(
                self.path.namespace,
                self.path.key,
                self.format(record) + "\n",
            )
        except Exception:
            self.handleError(record)


def write_stdout(text: str) -> None:
    """把结构化结果写到标准输出（无控制台时静默）。

    Args:
        text: 要输出的文本（不含换行）。
    """
    stream = sys.stdout
    if stream is None:
        return
    try:
        stream.write(text + "\n")
        stream.flush()
    except UnicodeEncodeError:
        encoded = text.encode(stream.encoding or "utf-8", "replace")
        stream.write(encoded.decode(stream.encoding or "utf-8", "replace") + "\n")


def write_stderr(text: str) -> None:
    """把错误信息写到标准错误（无控制台时静默）。

    Args:
        text: 要输出的文本（不含换行）。
    """
    stream = sys.stderr
    if stream is None:
        return
    stream.write(text + "\n")
