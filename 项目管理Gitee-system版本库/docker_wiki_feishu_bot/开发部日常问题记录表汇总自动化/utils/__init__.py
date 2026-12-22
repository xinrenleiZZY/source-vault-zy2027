"""通用工具层：无状态辅助函数，零反向依赖（不 import models / services / clients）。"""

from .cells import compact, is_blank, multiline, text_of, to_int
from .dates import date_range_text, parse_day, week_monday
from .logger import (
    build_log_path,
    configure_console,
    setup_logger,
    write_stderr,
    write_stdout,
)

__all__ = [
    # cells
    "compact",
    "is_blank",
    "multiline",
    "text_of",
    "to_int",
    # dates
    "date_range_text",
    "parse_day",
    "week_monday",
    # logger
    "build_log_path",
    "configure_console",
    "setup_logger",
    "write_stderr",
    "write_stdout",
]
