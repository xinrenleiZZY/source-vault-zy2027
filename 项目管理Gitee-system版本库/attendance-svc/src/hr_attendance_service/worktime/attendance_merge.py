from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable

from .models import decimal_text
from .rules import HOURS_PER_DAY, normalize_leave_type, parse_decimal

WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")

# 日度考勤表中与审批请假直接对应的列。
_LEAVE_HOUR_COLUMNS = {
    "sick": 29,
    "personal": 37,
    "prenatal": 39,
}
_LEAVE_DAY_COLUMNS = {
    "annual": 35,
    "adjustment": 36,
    "funeral": 30,
    "paternity": 32,
    "family_care": 33,
    "marriage": 34,
    "maternity": 38,
}


@dataclass(frozen=True, slots=True)
class ApprovedLeaveDay:
    employee_user_id: str
    name: str
    department: str
    work_date: date
    leave_type: str
    category: str
    hours: Decimal
    full_day: bool


def expand_approved_leave_rows(rows: Iterable[Any]) -> list[ApprovedLeaveDay]:
    """把请假审批行展开为按日期、按员工的已审批请假事实。"""
    expanded: list[ApprovedLeaveDay] = []
    for raw in rows or []:
        if not isinstance(raw, list) or len(raw) < 23:
            continue
        if str(raw[2] or "").strip() not in {"已同意", "APPROVED"}:
            continue
        start_at = _parse_datetime(raw[19])
        end_at = _parse_datetime(raw[20])
        covered_dates = _covered_dates(start_at, end_at)
        if not covered_dates:
            continue
        counted_hours = (
            parse_decimal(raw[22])
            if len(raw) > 22
            else None
        )
        if counted_hours is None and len(raw) > 21:
            counted_hours = parse_decimal(raw[21])
        if counted_hours is None and len(raw) > 39:
            counted_hours = parse_decimal(raw[39])
        if counted_hours is None:
            counted_hours = Decimal("0")

        leave_type = str(raw[18] or "").strip() or "请假"
        employee_user_id = str(raw[6] or "").strip()
        name = str(raw[7] or "").strip()
        department = str(raw[8] or "").strip()
        category = normalize_leave_type(leave_type)
        per_day = (counted_hours / len(covered_dates)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        remaining = counted_hours
        full_interval = (
            start_at is not None
            and end_at is not None
            and _local_time(start_at) == time.min
            and _local_time(end_at) == time.min
            and start_at < end_at
        )
        for index, work_date in enumerate(covered_dates):
            day_hours = (
                remaining
                if index == len(covered_dates) - 1
                else per_day
            )
            remaining -= day_hours
            expanded.append(
                ApprovedLeaveDay(
                    employee_user_id=employee_user_id,
                    name=name,
                    department=department,
                    work_date=work_date,
                    leave_type=leave_type,
                    category=category,
                    hours=day_hours,
                    full_day=full_interval,
                )
            )
    return expanded


def apply_approved_leave_days(
    values: list[Any],
    leave_days: Iterable[ApprovedLeaveDay],
) -> bool:
    """把已审批请假写入日度行；保留实际打卡结果，只补充/替换未来占位。"""
    facts = list(leave_days)
    if not facts:
        return False

    changed = False
    metric_totals: dict[int, Decimal] = {}
    for fact in facts:
        metric = _leave_metric(fact)
        if metric is None:
            continue
        column_index, quantity = metric
        metric_totals[column_index] = (
            metric_totals.get(column_index, Decimal("0")) + quantity
        )

    for column_index, quantity in metric_totals.items():
        if column_index >= len(values):
            continue
        current = parse_decimal(values[column_index]) or Decimal("0")
        values[column_index] = _plain_number(current + quantity)
        changed = True

    existing_result = str(values[6] or "").strip() if len(values) > 6 else ""
    start_time = values[5] if len(values) > 5 else None
    end_time = values[7] if len(values) > 7 else None
    if _can_apply_status(existing_result, start_time, end_time) and len(values) > 6:
        values[6] = format_approved_leave_status(existing_result, facts)
        changed = True
    return changed


def build_approved_leave_daily_row(
    *,
    column_count: int,
    display_name: str,
    department: str,
    leave_days: Iterable[ApprovedLeaveDay],
) -> list[Any]:
    facts = list(leave_days)
    first = facts[0]
    values: list[Any] = [None] * max(column_count, 47)
    values[0] = display_name or first.name
    values[1] = department or first.department
    values[2] = first.work_date.isoformat()
    values[3] = WEEKDAYS[first.work_date.weekday()]
    values[4] = "-"
    values[5] = "-"
    values[6] = "尚未打卡"
    values[7] = "-"
    apply_approved_leave_days(values, facts)
    return values[:column_count]


def format_approved_leave_status(
    existing_result: str,
    leave_days: Iterable[ApprovedLeaveDay],
) -> str:
    facts = list(leave_days)
    leaves = list(dict.fromkeys(item.leave_type for item in facts if item.leave_type))
    leave_label = "、".join(leaves) or "请假"
    total_hours = sum((item.hours for item in facts), Decimal("0"))
    hours_label = decimal_text(total_hours) or "0"
    if "无需打卡" in existing_result:
        return f"无需打卡(请假：{leave_label} · {hours_label}h · 已审批)"
    return f"请假({leave_label} · {hours_label}h · 已审批)"


def _leave_metric(
    fact: ApprovedLeaveDay,
) -> tuple[int, Decimal] | None:
    leave_type = fact.leave_type.strip()
    if "产检" in leave_type:
        return 39, fact.hours
    if "陪产" in leave_type:
        return 32, fact.hours / HOURS_PER_DAY
    if "产假" in leave_type:
        return 38, fact.hours / HOURS_PER_DAY
    if "哺乳" in leave_type:
        return 31, fact.hours * Decimal("60")
    if fact.category in _LEAVE_HOUR_COLUMNS:
        return _LEAVE_HOUR_COLUMNS[fact.category], fact.hours
    if fact.category in _LEAVE_DAY_COLUMNS:
        return _LEAVE_DAY_COLUMNS[fact.category], fact.hours / HOURS_PER_DAY
    return None


def _can_apply_status(
    existing_result: str,
    start_time: Any,
    end_time: Any,
) -> bool:
    if _has_clock_value(start_time) or _has_clock_value(end_time):
        return False
    normalized = existing_result.replace(" ", "").replace("　", "")
    if not normalized or normalized in {"-", "--"}:
        return True
    return any(
        token in normalized
        for token in ("尚未打卡", "未打卡", "无需打卡", "请假")
    )


def _has_clock_value(value: Any) -> bool:
    text = str(value or "").strip()
    return bool(text and text not in {"-", "--"})


def _covered_dates(
    start_at: datetime | None,
    end_at: datetime | None,
) -> list[date]:
    if start_at is None or end_at is None or end_at <= start_at:
        return []
    last_date = (
        end_at.date()
        if _local_time(end_at) != time.min
        else end_at.date() - timedelta(days=1)
    )
    dates: list[date] = []
    cursor = start_at.date()
    while cursor <= last_date:
        dates.append(cursor)
        cursor += timedelta(days=1)
    return dates


def _parse_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _local_time(value: datetime) -> time:
    parsed = value.timetz()
    return parsed.replace(tzinfo=None)


def _plain_number(value: Decimal) -> int | float:
    normalized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if normalized == normalized.to_integral():
        return int(normalized)
    return float(normalized)
