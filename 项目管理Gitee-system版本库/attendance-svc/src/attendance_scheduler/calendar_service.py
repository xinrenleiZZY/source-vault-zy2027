from __future__ import annotations

import re
from datetime import date, timedelta


WEEKDAY_CODES = (
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
    "SUNDAY",
)

WEEKDAY_LABELS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def parse_month(value: str) -> tuple[date, date]:
    if not re.fullmatch(r"\d{4}-\d{2}", value):
        raise ValueError("month must use YYYY-MM")
    year, month = map(int, value.split("-"))
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)
    return start, end


def month_days(value: str) -> list[date]:
    start, end = parse_month(value)
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def weekday_code(value: date) -> str:
    return WEEKDAY_CODES[value.weekday()]


def monday_of(value: date) -> date:
    return value - timedelta(days=value.weekday())


def week_index(value: date, anchor_monday: date) -> int:
    return (monday_of(value) - anchor_monday).days // 7


def is_double_rest_week(
    value: date,
    anchor_monday: date,
    phase_offset: int,
) -> bool:
    return (week_index(value, anchor_monday) + phase_offset) % 2 == 0


def week_type(
    value: date,
    anchor_monday: date,
    phase_offset: int,
) -> str:
    return (
        "DOUBLE_REST_WEEK"
        if is_double_rest_week(value, anchor_monday, phase_offset)
        else "SINGLE_REST_WEEK"
    )


def date_header(value: date) -> str:
    return f"{value.year}/{value.month}/{value.day}\n{WEEKDAY_LABELS[value.weekday()]}"


def column_number(column: str) -> int:
    value = 0
    for char in column.upper():
        if not ("A" <= char <= "Z"):
            raise ValueError(f"invalid column: {column}")
        value = value * 26 + ord(char) - ord("A") + 1
    return value


def column_letter(value: int) -> str:
    if value < 1:
        raise ValueError("column number must be positive")
    result = ""
    while value:
        value, remainder = divmod(value - 1, 26)
        result = chr(ord("A") + remainder) + result
    return result


def cell_ref(row: int, column: int | str) -> str:
    column_value = column_number(column) if isinstance(column, str) else column
    return f"{column_letter(column_value)}{row}"
