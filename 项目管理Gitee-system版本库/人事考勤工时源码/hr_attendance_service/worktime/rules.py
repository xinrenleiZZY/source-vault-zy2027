from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

STANDARD_START = time(8, 45)
STANDARD_END = time(18, 0)
LATE_GRACE_MINUTES = 15
LATE_DEDUCTION_RATE = Decimal("4") / Decimal("60")
HOURS_PER_DAY = Decimal("8")

CATEGORY_LABELS: dict[str, str] = {
    "sick": "病假",
    "annual": "年假",
    "personal": "事假",
    "maternity_paternity_prenatal": "产假/陪产假/产检假",
    "family_care": "亲情关怀假期",
    "funeral": "丧假",
    "marriage": "婚假",
    "adjustment": "调休",
    "other": "其他假期",
}

_LEAVE_ALIASES: dict[str, str] = {
    "病假": "sick",
    "sick": "sick",
    "sick leave": "sick",
    "年假": "annual",
    "annual": "annual",
    "annual leave": "annual",
    "事假": "personal",
    "personal": "personal",
    "personal leave": "personal",
    "产假": "maternity_paternity_prenatal",
    "陪产假": "maternity_paternity_prenatal",
    "产检假": "maternity_paternity_prenatal",
    "maternity": "maternity_paternity_prenatal",
    "paternity": "maternity_paternity_prenatal",
    "prenatal": "maternity_paternity_prenatal",
    "亲情陪护假": "family_care",
    "亲情关怀假": "family_care",
    "family care": "family_care",
    "丧假": "funeral",
    "funeral": "funeral",
    "婚假": "marriage",
    "marriage": "marriage",
    "调休假": "adjustment",
    "新年调休": "adjustment",
    "compensatory": "adjustment",
    "comp time": "adjustment",
}


def parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "--"}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_date(value: Any) -> date | None:
    if isinstance(value, dict):
        value = value.get("text") or value.get("value")
    text = str(value or "").strip()
    if not text:
        return None
    compact = text.replace("-", "").replace("/", "")
    if len(compact) == 8 and compact.isdigit():
        return date(int(compact[:4]), int(compact[4:6]), int(compact[6:8]))
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, pattern)
            except ValueError:
                continue
    return None


def parse_clock_minutes(value: Any) -> int | None:
    text = str(value or "").strip()
    if not text or text in {"-", "--"}:
        return None
    parts = text.split(":")
    if len(parts) < 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def calculate_late_minutes(start_time: Any, result: Any) -> int:
    if str(result or "").strip() != "迟到":
        return 0
    minutes = parse_clock_minutes(start_time)
    if minutes is None:
        return 0
    return max(minutes - (STANDARD_START.hour * 60 + STANDARD_START.minute), 0)


def calculate_late_deduction_hours(late_minutes: int) -> Decimal:
    countable = max(late_minutes - LATE_GRACE_MINUTES, 0)
    return Decimal(countable) * LATE_DEDUCTION_RATE


def calculate_policy_overtime_hours(
    policy: str,
    start_time: Any,
    end_time: Any,
) -> Decimal:
    """Reconciliation implementation of the legacy classified clock-overtime rules."""
    end_minutes = parse_clock_minutes(end_time)
    if end_minutes is None:
        return Decimal("0")
    start_minutes = parse_clock_minutes(start_time)
    standard_start = STANDARD_START.hour * 60 + STANDARD_START.minute
    standard_end = STANDARD_END.hour * 60 + STANDARD_END.minute
    if start_minutes is None:
        start_minutes = standard_start
    if end_minutes < start_minutes:
        end_minutes += 24 * 60
    elif end_minutes < standard_end:
        return Decimal("0")
    after = max(end_minutes - standard_end, 0)
    key = policy.strip().lower()
    if key == "yiwu":
        before = max(standard_start - start_minutes, 0)
        if before >= 30:
            return Decimal((before + after) // 60)
        full_hours = after // 60
        remainder = after % 60
        if remainder == 0:
            return Decimal(full_hours)
        shortfall = 60 - remainder
        if shortfall <= 2 and before >= shortfall:
            return Decimal(full_hours + 1)
        return Decimal(full_hours)
    if key == "warehouse":
        return Decimal(after // 30) * Decimal("0.5")
    return Decimal(after // 60)


def overtime_policy_for(*parts: Any) -> str:
    text = "".join(str(item or "") for item in parts)
    if "义乌" in text:
        return "yiwu"
    if "仓库" in text:
        return "warehouse"
    return "normal"


def calculate_day_policy_overtime(
    policy: str,
    *,
    start_time: Any,
    start_result: Any,
    end_time: Any,
    end_result: Any,
    source_overtime_missing: bool,
) -> Decimal | None:
    end_minutes = parse_clock_minutes(end_time)
    if end_minutes is None:
        result_text = f"{start_result or ''} {end_result or ''}"
        if any(token in result_text for token in ("无需打卡", "休息", "未排班")):
            return Decimal("0")
        return None
    start_minutes = parse_clock_minutes(start_time)
    rest_result = "无需打卡(休息)"
    normal_rest_day_clock = (
        source_overtime_missing
        and start_minutes is not None
        and str(start_result or "").strip() == rest_result
        and str(end_result or "").strip() == rest_result
    )
    if (
        not normal_rest_day_clock
        and str(start_result or "").strip() == rest_result
        and start_minutes is not None
    ):
        return Decimal("0")
    return calculate_policy_overtime_hours(policy, start_time, end_time)


def normalize_leave_type(value: Any) -> str:
    text = str(value or "").strip()
    return _LEAVE_ALIASES.get(text.lower(), _LEAVE_ALIASES.get(text, "other"))


def convert_leave_hours(interval: Any, unit: Any) -> Decimal:
    raw = parse_decimal(interval)
    if raw is None or raw < 0:
        raise ValueError("leave interval must be a non-negative number")
    unit_text = str(unit or "").strip().upper()
    if unit_text in {"HOUR", "HOURS", "小时"}:
        return raw
    if unit_text in {"DAY", "DAYS", "天"}:
        return raw * HOURS_PER_DAY
    if unit_text in {"HALF_DAY", "HALF-DAY", "半天"}:
        return raw * HOURS_PER_DAY / Decimal("2")
    if unit_text in {"MINUTE", "MINUTES", "分钟"}:
        return raw / Decimal("60")
    raise ValueError(f"unsupported leave unit: {unit}")


def round_leave_hours(category: str, raw_hours: Decimal) -> Decimal:
    """Preserve the legacy full-day uplift for sick/personal leave only."""
    if category not in {"sick", "personal"} or raw_hours <= 0:
        return raw_hours
    days = (raw_hours / HOURS_PER_DAY).quantize(
        Decimal("1"),
        rounding=ROUND_HALF_UP,
    )
    nearest = days * HOURS_PER_DAY
    if nearest > 0 and Decimal("0") < nearest - raw_hours <= Decimal("1"):
        return nearest
    return raw_hours


def approval_category(definition_name: str) -> str | None:
    name = definition_name.strip().lower()
    if "请假" in name or name == "leave" or "leave request" in name:
        return "leave"
    if (
        "补卡" in name
        or "clock-in/out correction" in name
        or "clock correction" in name
        or "remedy" in name
    ):
        return "makeup"
    if "加班" in name or name in {"overtime", "ot"} or "overtime" in name:
        return "overtime"
    return None
