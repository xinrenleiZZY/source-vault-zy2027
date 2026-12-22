"""festival_calendar 的去年、今年、下年三年度视图与自动同步。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.festival_calendar import FestivalCalendar
from app.services.festival_lifecycle import shift_festival_periods

WINDOW_OFFSETS = (-1, 0, 1)

FIELD_NAMES = (
    "festival",
    "festival_en",
    "listing_start",
    "festival_date",
    "festival_end",
    "festival_periods",
    "hot_period",
    "hot_start_month",
    "hot_end_month",
    "launch_stage",
    "growth_stage",
    "mature_stage",
    "decline_stage",
    "notes",
    "festival_kind",
)
DATE_FIELDS = ("listing_start", "festival_date", "festival_end")


def shift_datetime_years(value, years: int):
    """日期整体平移年份；2 月 29 日落到非闰年时收敛到 2 月 28 日。"""
    if value is None or not years:
        return value
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def shifted_payload(source: FestivalCalendar, target_year: int) -> dict:
    """按目标周期年从一条基准记录生成待写入字段，不包含主键和创建时间。"""
    delta = target_year - int(source.festival_year)
    payload: dict = {}
    for field in FIELD_NAMES:
        value = getattr(source, field, None)
        if field in DATE_FIELDS:
            value = shift_datetime_years(value, delta)
        elif field == "festival_periods" and value:
            value, _ = shift_festival_periods(value, delta)
        payload[field] = value
    payload.update(
        {
            "series_key": source.series_key,
            "festival_year": target_year,
            "is_manual": False,
        }
    )
    return payload


def apply_shifted_payload(target: FestivalCalendar, source: FestivalCalendar) -> bool:
    """仅更新自动生成的相邻年度记录；人工记录保持不变。"""
    if bool(getattr(target, "is_manual", False)):
        return False
    payload = shifted_payload(source, int(target.festival_year))
    changed = False
    for field, value in payload.items():
        if getattr(target, field, None) != value:
            setattr(target, field, value)
            changed = True
    return changed


def _nearest_record(records: list[FestivalCalendar], target_year: int):
    return min(
        records,
        key=lambda row: (
            abs(int(row.festival_year) - target_year),
            0
            if bool(getattr(row, "is_manual", False))
            else 1,
            row.id or 0,
        ),
    )


async def sync_festival_year_window(
    session: AsyncSession,
    center_year: int | None = None,
    *,
    update_auto: bool = False,
    commit: bool = False,
) -> dict:
    """确保每个节日系列都有去年、今年、下年记录。

    - 缺少目标年份时自动从最接近的系列记录平移生成；
    - `update_auto=True` 时同步已有自动记录，但绝不覆盖 `is_manual=True`；
    - 不删除窗口外历史记录。
    """
    center = int(center_year or date.today().year)
    rows = (await session.execute(select(FestivalCalendar))).scalars().all()
    groups: dict[str, list[FestivalCalendar]] = defaultdict(list)
    for row in rows:
        if not getattr(row, "series_key", None):
            row.series_key = f"legacy-{row.id}"
        if not getattr(row, "festival_year", None):
            row.festival_year = center
        groups[row.series_key].append(row)

    created = updated = preserved_manual = 0
    for series_rows in groups.values():
        by_year = {int(row.festival_year): row for row in series_rows}
        center_row = by_year.get(center)
        if center_row is None:
            source = _nearest_record(series_rows, center)
            center_row = FestivalCalendar(**shifted_payload(source, center))
            session.add(center_row)
            by_year[center] = center_row
            series_rows.append(center_row)
            created += 1

        for offset in WINDOW_OFFSETS:
            target_year = center + offset
            if target_year == center:
                continue
            target = by_year.get(target_year)
            if target is None:
                target = FestivalCalendar(**shifted_payload(center_row, target_year))
                session.add(target)
                by_year[target_year] = target
                series_rows.append(target)
                created += 1
                continue
            if bool(getattr(target, "is_manual", False)):
                preserved_manual += 1
                continue
            if update_auto and apply_shifted_payload(target, center_row):
                updated += 1

    if commit:
        await session.commit()
    return {
        "center_year": center,
        "years": [center - 1, center, center + 1],
        "rows_created": created,
        "rows_updated": updated,
        "manual_rows_preserved": preserved_manual,
    }


def festival_year_for(value: date | datetime | None = None) -> int:
    target = value or date.today()
    return target.year
