from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

DayType = Literal["STATUTORY_HOLIDAY", "MAKEUP_WORKDAY"]


HOLIDAY_RANGES: dict[str, dict[int, list[dict[str, str]]]] = {
    "CN": {
        2025: [
            {"name": "元旦", "start": "2025-01-01", "end": "2025-01-01", "type": "STATUTORY_HOLIDAY"},
            {"name": "春节", "start": "2025-01-28", "end": "2025-02-04", "type": "STATUTORY_HOLIDAY"},
            {"name": "春节调休补班", "start": "2025-01-26", "end": "2025-01-26", "type": "MAKEUP_WORKDAY"},
            {"name": "春节调休补班", "start": "2025-02-08", "end": "2025-02-08", "type": "MAKEUP_WORKDAY"},
            {"name": "清明节", "start": "2025-04-04", "end": "2025-04-06", "type": "STATUTORY_HOLIDAY"},
            {"name": "劳动节", "start": "2025-05-01", "end": "2025-05-05", "type": "STATUTORY_HOLIDAY"},
            {"name": "劳动节调休补班", "start": "2025-04-27", "end": "2025-04-27", "type": "MAKEUP_WORKDAY"},
            {"name": "端午节", "start": "2025-05-31", "end": "2025-06-02", "type": "STATUTORY_HOLIDAY"},
            {"name": "国庆节、中秋节", "start": "2025-10-01", "end": "2025-10-08", "type": "STATUTORY_HOLIDAY"},
            {"name": "国庆节调休补班", "start": "2025-09-28", "end": "2025-09-28", "type": "MAKEUP_WORKDAY"},
            {"name": "国庆节调休补班", "start": "2025-10-11", "end": "2025-10-11", "type": "MAKEUP_WORKDAY"},
        ],
        2026: [
            {"name": "元旦", "start": "2026-01-01", "end": "2026-01-03", "type": "STATUTORY_HOLIDAY"},
            {"name": "元旦调休补班", "start": "2026-01-04", "end": "2026-01-04", "type": "MAKEUP_WORKDAY"},
            {"name": "春节", "start": "2026-02-15", "end": "2026-02-23", "type": "STATUTORY_HOLIDAY"},
            {"name": "春节调休补班", "start": "2026-02-14", "end": "2026-02-14", "type": "MAKEUP_WORKDAY"},
            {"name": "春节调休补班", "start": "2026-02-28", "end": "2026-02-28", "type": "MAKEUP_WORKDAY"},
            {"name": "清明节", "start": "2026-04-04", "end": "2026-04-06", "type": "STATUTORY_HOLIDAY"},
            {"name": "劳动节", "start": "2026-05-01", "end": "2026-05-05", "type": "STATUTORY_HOLIDAY"},
            {"name": "劳动节调休补班", "start": "2026-05-09", "end": "2026-05-09", "type": "MAKEUP_WORKDAY"},
            {"name": "端午节", "start": "2026-06-19", "end": "2026-06-21", "type": "STATUTORY_HOLIDAY"},
            {"name": "中秋节", "start": "2026-09-25", "end": "2026-09-27", "type": "STATUTORY_HOLIDAY"},
            {"name": "国庆节", "start": "2026-10-01", "end": "2026-10-07", "type": "STATUTORY_HOLIDAY"},
            {"name": "国庆节调休补班", "start": "2026-09-20", "end": "2026-09-20", "type": "MAKEUP_WORKDAY"},
            {"name": "国庆节调休补班", "start": "2026-10-10", "end": "2026-10-10", "type": "MAKEUP_WORKDAY"},
        ],
        2027: [
            {"name": "元旦", "start": "2027-01-01", "end": "2027-01-03", "type": "STATUTORY_HOLIDAY"},
            {"name": "春节", "start": "2027-02-05", "end": "2027-02-13", "type": "STATUTORY_HOLIDAY"},
            {"name": "春节调休补班", "start": "2027-01-31", "end": "2027-01-31", "type": "MAKEUP_WORKDAY"},
            {"name": "春节调休补班", "start": "2027-02-14", "end": "2027-02-14", "type": "MAKEUP_WORKDAY"},
            {"name": "清明节", "start": "2027-04-03", "end": "2027-04-05", "type": "STATUTORY_HOLIDAY"},
            {"name": "劳动节", "start": "2027-05-01", "end": "2027-05-05", "type": "STATUTORY_HOLIDAY"},
            {"name": "劳动节调休补班", "start": "2027-05-08", "end": "2027-05-08", "type": "MAKEUP_WORKDAY"},
            {"name": "端午节", "start": "2027-06-09", "end": "2027-06-09", "type": "STATUTORY_HOLIDAY"},
            {"name": "中秋节", "start": "2027-09-15", "end": "2027-09-15", "type": "STATUTORY_HOLIDAY"},
            {"name": "国庆节", "start": "2027-10-01", "end": "2027-10-07", "type": "STATUTORY_HOLIDAY"},
            {"name": "国庆节调休补班", "start": "2027-09-26", "end": "2027-09-26", "type": "MAKEUP_WORKDAY"},
            {"name": "国庆节调休补班", "start": "2027-10-09", "end": "2027-10-09", "type": "MAKEUP_WORKDAY"},
        ],
    }
}

HOLIDAY_SOURCES = {
    "CN": "国务院办公厅 2025—2027 年部分节假日安排通知",
}


def holiday_years(country: str) -> list[int]:
    return sorted(HOLIDAY_RANGES.get(country, {}))


def holiday_items(country: str, year: int) -> list[dict[str, str]]:
    ranges = HOLIDAY_RANGES.get(country, {}).get(year)
    if ranges is None:
        raise ValueError(f"unsupported holiday year: {country} {year}")
    items: list[dict[str, str]] = []
    for item in ranges:
        cursor = date.fromisoformat(item["start"])
        end = date.fromisoformat(item["end"])
        while cursor <= end:
            items.append(
                {
                    "work_date": cursor.isoformat(),
                    "day_type": item["type"],
                    "name": item["name"],
                }
            )
            cursor += timedelta(days=1)
    return sorted(items, key=lambda item: item["work_date"])
