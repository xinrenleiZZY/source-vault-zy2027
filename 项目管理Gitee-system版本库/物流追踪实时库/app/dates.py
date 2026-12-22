"""日期解析与到货时间计算（纯函数，不依赖配置）。

表格里的"预计到港时间"大多不带年份（例如 `9/13`），解析时以"数据文件导出时间/推送日期"
为锚点，选择离锚点最近的自然年份。

**关键区分（CR-5.6）**：字段缺失返回 `None`（合法，"本来就没数据"）；
字段存在但无法解析抛 `DateParseError`（异常，必须让调用方看见）。
"""

from __future__ import annotations

import datetime as dt
import re

DateLike = str | int | float | dt.date | dt.datetime | None

_EXPLICIT_YEAR = re.compile(
    r"^\s*(?P<y>\d{4})\s*[年/\-.年]\s*(?P<m>\d{1,2})\s*[月/\-.]\s*(?P<d>\d{1,2})\s*(?:日)?\s*$"
)
_YEARLESS = re.compile(r"^\s*(?P<m>\d{1,2})\s*[月/\-.]\s*(?P<d>\d{1,2})\s*(?:日)?\s*$")

# Excel 序列日期的合法区间（1900 系）
_EXCEL_SERIAL_MIN = 20000
_EXCEL_SERIAL_MAX = 80000


class DateParseError(ValueError):
    """字段存在但无法解析为日期。"""


def _is_blank(value: DateLike) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _from_excel_serial(value: int | float) -> dt.date | None:
    number = float(value)
    if not (_EXCEL_SERIAL_MIN <= number <= _EXCEL_SERIAL_MAX):
        return None
    try:
        return dt.date(1899, 12, 30) + dt.timedelta(days=number)
    except (OverflowError, ValueError):
        return None


def _from_text(text: str, anchor: dt.date | None) -> dt.date | None:
    if len(text) >= 10:
        try:
            return dt.date.fromisoformat(text[:10])
        except ValueError:
            pass
    explicit = _EXPLICIT_YEAR.match(text)
    if explicit:
        try:
            return dt.date(
                int(explicit.group("y")), int(explicit.group("m")), int(explicit.group("d"))
            )
        except ValueError:
            return None
    yearless = _YEARLESS.match(text)
    if not yearless:
        return None
    month = int(yearless.group("m"))
    day = int(yearless.group("d"))
    pivot = anchor or dt.date.today()
    candidates = []
    for year in (pivot.year - 1, pivot.year, pivot.year + 1):
        try:
            candidates.append(dt.date(year, month, day))
        except ValueError:
            continue
    if not candidates:
        return None
    return min(candidates, key=lambda item: abs((item - pivot).days))


def parse_date(value: DateLike, anchor: dt.date | None = None) -> dt.date | None:
    """解析日期。空值返回 None；有值但解析不了抛 `DateParseError`。"""
    if _is_blank(value):
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, bool):
        raise DateParseError(f"日期不是合法类型: {type(value).__name__}")
    if isinstance(value, (int, float)):
        parsed = _from_excel_serial(value)
        if parsed is None:
            raise DateParseError("Excel 序列日期超出合理区间")
        return parsed
    text = str(value).strip()
    parsed = _from_text(text, anchor)
    if parsed is None:
        raise DateParseError(f"无法识别的日期写法: {text[:32]}")
    return parsed


def to_iso(value: DateLike, anchor: dt.date | None = None) -> str | None:
    parsed = parse_date(value, anchor)
    return parsed.isoformat() if parsed else None


def arrival_date(eta_iso: str | None, offset_days: int) -> str | None:
    """到货时间 = 预计到港时间 + offset_days。"""
    if not eta_iso:
        return None
    try:
        eta = dt.date.fromisoformat(eta_iso)
    except ValueError:
        return None
    return (eta + dt.timedelta(days=offset_days)).isoformat()


__all__ = ["DateLike", "DateParseError", "arrival_date", "parse_date", "to_iso"]
