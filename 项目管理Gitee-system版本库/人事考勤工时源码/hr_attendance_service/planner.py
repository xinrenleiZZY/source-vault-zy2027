from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .schemas import RuleDefinition


WEEKDAY_CODES = (
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
    "SUNDAY",
)


@dataclass(frozen=True, slots=True)
class PlannedDay:
    work_date: date
    day_state: str
    day_source: str


def month_days(month: str) -> list[date]:
    year_text, month_text = month.split("-", 1)
    year = int(year_text)
    month_number = int(month_text)
    start = date(year, month_number, 1)
    if month_number == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month_number + 1, 1) - timedelta(days=1)
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def _weekday_code(work_date: date) -> str:
    return WEEKDAY_CODES[work_date.weekday()]


def _base_day_state(definition: RuleDefinition, work_date: date) -> str:
    if definition.mode == "DEFAULT_WORKDAY":
        return "WORK"

    if definition.mode == "WEEKLY_PATTERN":
        weekday = _weekday_code(work_date)
        if definition.rest_weekdays and weekday in definition.rest_weekdays:
            return "REST"
        if definition.work_weekdays and weekday not in definition.work_weekdays:
            return "REST"
        return "WORK"

    if definition.mode == "CYCLE_PATTERN":
        anchor = definition.cycle_anchor_date
        if anchor is None or not definition.cycle_days:
            raise ValueError("invalid CYCLE_PATTERN definition")
        index = (work_date - anchor).days % len(definition.cycle_days)
        return definition.cycle_days[index]

    if definition.mode == "EXPLICIT_DATES":
        return "REST" if work_date in definition.explicit_rest_dates else "WORK"

    raise ValueError(f"unsupported rule mode: {definition.mode}")


def plan_month(
    definition: RuleDefinition,
    month: str,
    *,
    holidays: dict[date, tuple[str, str]] | None = None,
    overrides: dict[date, tuple[str, bool]] | None = None,
) -> list[PlannedDay]:
    """Calculate one employee's month using the agreed priority order."""
    holidays = holidays or {}
    overrides = overrides or {}
    return [
        plan_day(
            definition,
            work_date,
            calendar_item=holidays.get(work_date),
            override=overrides.get(work_date),
        )
        for work_date in month_days(month)
    ]


def plan_day(
    definition: RuleDefinition,
    work_date: date,
    *,
    calendar_item: tuple[str, str] | None = None,
    override: tuple[str, bool] | None = None,
) -> PlannedDay:
    day_state = _base_day_state(definition, work_date)
    source = "BASE_RULE"

    if calendar_item:
        day_type, _name = calendar_item
        if day_type in {"STATUTORY_HOLIDAY", "COMPANY_HOLIDAY"}:
            day_state = "REST"
            source = "HOLIDAY_OVERRIDE"
        elif day_type == "MAKEUP_WORKDAY":
            day_state = "WORK"
            source = "MAKEUP_OVERRIDE"

    if work_date in definition.explicit_rest_dates:
        day_state = "REST"
        source = "COMPANY_SPECIAL_OVERRIDE"
    elif work_date in definition.explicit_work_dates:
        day_state = "WORK"
        source = "COMPANY_SPECIAL_OVERRIDE"

    if override:
        target_shift_id, allow_holiday_work = override
        is_holiday = calendar_item and calendar_item[0] in {
            "STATUTORY_HOLIDAY",
            "COMPANY_HOLIDAY",
        }
        if is_holiday and target_shift_id != "0" and not allow_holiday_work:
            raise ValueError(
                f"manual holiday work requires approval on {work_date}"
            )
        day_state = "REST" if target_shift_id == "0" else "WORK"
        source = "MANUAL_OVERRIDE"

    return PlannedDay(
        work_date=work_date,
        day_state=day_state,
        day_source=source,
    )
