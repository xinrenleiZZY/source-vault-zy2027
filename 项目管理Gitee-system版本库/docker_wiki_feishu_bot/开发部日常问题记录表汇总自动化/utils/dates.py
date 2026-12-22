"""源表日期解析。

源表 A 列是人工填写的，写法很杂（`2026-10-13` / `2026/10/12` / `2026/10/7` /
`2026.10.13` / `2026年10月13日` / 带时间 …）。这里用**正则抽取年月日**而不是
格式列表：任意分隔符 + 任意补零组合一次覆盖，减少"认不出来"导致的误报。
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from .cells import text_of

# 年-分隔符-月-分隔符-日（分隔符支持 - / . 年月日，两侧空白随意）
_DATE_RE = re.compile(r"(\d{4})\s*[-/.年月]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")
_YYYYMMDD_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
# Excel 序列号（1900 日期系统）基准
EXCEL_EPOCH = date(1899, 12, 30)
# 只把 1954~2064 之间的数字当序列号，避免把普通数字误判成日期
EXCEL_SERIAL_MIN = 20000
EXCEL_SERIAL_MAX = 60000


def _safe_date(year: str | int, month: str | int, day: str | int) -> date | None:
    """构造日期，非法组合（13 月 / 2月30）返回 None。

    Args:
        year: 年。
        month: 月。
        day: 日。

    Returns:
        合法日期；非法返回 None。
    """
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def _from_excel_serial(text: str) -> date | None:
    """把 Excel 序列号（如 `46288.666`）转成日期。

    Args:
        text: 单元格文本。

    Returns:
        日期；不在合理区间或非数字返回 None。
    """
    try:
        number = float(text)
    except ValueError:
        return None
    if not EXCEL_SERIAL_MIN <= number <= EXCEL_SERIAL_MAX:
        return None
    return EXCEL_EPOCH + timedelta(days=int(number))


def parse_day(value: Any) -> date | None:
    """解析日期单元格。

    Args:
        value: 单元格原值（str / int / float / None）。

    Returns:
        解析出的日期；无法识别或非法日期返回 None。
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = text_of(value)
    if not text:
        return None
    match = _DATE_RE.search(text)
    if match:
        return _safe_date(*match.groups())
    digits = _YYYYMMDD_RE.match(text)
    if digits:
        return _safe_date(*digits.groups())
    return _from_excel_serial(text)


def week_monday(day: date) -> date:
    """取该日期所在自然周的周一。

    Args:
        day: 任意日期。

    Returns:
        所在周的周一。
    """
    return day - timedelta(days=day.weekday())


def date_range_text(start: date, end: date) -> str:
    """给出周期的日期范围文本（同月省月份、跳月展开）。

    Args:
        start: 起始日（周一）。
        end: 结束日。

    Returns:
        同月 `5-10`；跳月 `11/30-12/5`。
    """
    if start.month == end.month:
        return f"{start.day}-{end.day}"
    return f"{start.month}/{start.day}-{end.month}/{end.day}"
