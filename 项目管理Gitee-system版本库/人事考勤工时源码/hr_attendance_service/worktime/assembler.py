from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

from .models import (
    AttendanceDay,
    EmployeeProfile,
    LeaveFact,
    MakeupFact,
    OvertimeFact,
    PeriodWindow,
    PersonSummary,
    WorktimeReport,
)
from .rules import (
    calculate_day_policy_overtime,
    calculate_late_deduction_hours,
    calculate_late_minutes,
    overtime_policy_for,
    parse_date,
    parse_decimal,
)

CODE_DATE = "51201"
CODE_NAME = "50101"
CODE_DEPARTMENT = "50102"
CODE_SHIFT = "51202"
CODE_GROUP = "51203"
CODE_EXPECTED = "51302"
CODE_ACTUAL = "51303"
CODE_OVERTIME = "51307"
CODE_LEAVE = "51401"
CODE_START_TIME = "51502-1-1"
CODE_START_RESULT = "51503-1-1"
CODE_END_TIME = "51502-1-2"
CODE_END_RESULT = "51503-1-2"

METRIC_TITLES: dict[str, tuple[str, ...]] = {
    "overtime_total": ("加班时长", "加班总时长(小时)"),
    "rest_day_overtime": ("休息日加班(小时)",),
    "holiday_overtime": ("节假日加班(小时)",),
    "paid_overtime": ("加班总时长 - 计加班费(小时)",),
    "comp_overtime": ("加班总时长 - 计调休(小时)",),
}


def parse_attendance_day(
    company_id: str,
    person_day: dict[str, Any],
) -> AttendanceDay | None:
    datas = person_day.get("datas") or []
    values = {str(item.get("code")): _text(item.get("value")) for item in datas}
    work_date = parse_date(values.get(CODE_DATE))
    employee_id = str(person_day.get("user_id") or "").strip()
    if work_date is None or not employee_id:
        return None
    metrics = {
        key: _metric_value(datas, titles)
        for key, titles in METRIC_TITLES.items()
    }
    return AttendanceDay(
        company_id=company_id,
        employee_id=employee_id,
        work_date=work_date,
        name=_first_nonempty(values.get(CODE_NAME), person_day.get("name")),
        department=values.get(CODE_DEPARTMENT, ""),
        attendance_group=values.get(CODE_GROUP, ""),
        shift=values.get(CODE_SHIFT, ""),
        start_time=values.get(CODE_START_TIME, ""),
        start_result=values.get(CODE_START_RESULT, ""),
        end_time=values.get(CODE_END_TIME, ""),
        end_result=values.get(CODE_END_RESULT, ""),
        expected_hours=parse_decimal(values.get(CODE_EXPECTED)),
        actual_hours=parse_decimal(values.get(CODE_ACTUAL)),
        leave_hours=parse_decimal(values.get(CODE_LEAVE)),
        overtime_hours=metrics.get("overtime_total"),
        metrics=metrics,
        raw_values=values,
    )


def build_report(
    *,
    company_id: str,
    company_name: str,
    period: PeriodWindow,
    group_names: Iterable[str],
    group_members: dict[str, list[str]],
    profiles: dict[str, EmployeeProfile],
    parsed_days: Iterable[AttendanceDay],
    leave_facts: Iterable[LeaveFact],
    makeup_facts: Iterable[MakeupFact],
    overtime_facts: Iterable[OvertimeFact],
    approval_bindings: dict[str, list[str]],
    generated_at: datetime,
    source_counts: dict[str, int],
    warnings: Iterable[str] = (),
) -> WorktimeReport:
    selected_groups = tuple(group_names)
    selected_group_set = set(selected_groups)
    all_days = [
        item
        for item in parsed_days
        if period.start_date <= item.work_date <= period.end_date
    ]
    target_days = [
        item for item in all_days if item.attendance_group in selected_group_set
    ]
    leaves_in_period = [
        item for item in leave_facts if _leave_overlaps(item, period)
    ]
    makeups_in_period = [
        item
        for item in makeup_facts
        if item.remedy_date is None
        or period.start_date <= item.remedy_date <= period.end_date
    ]
    overtime_in_period = [
        item for item in overtime_facts if _overtime_in_period(item, period)
    ]
    summaries = _summarize(
        company_id=company_id,
        target_days=target_days,
        all_days=all_days,
        profiles=profiles,
        leaves=leaves_in_period,
        makeups=makeups_in_period,
        overtime=overtime_in_period,
    )
    issues = list(warnings)
    return WorktimeReport(
        company_id=company_id,
        company_name=company_name,
        period=period,
        group_names=selected_groups,
        generated_at=generated_at,
        summaries=tuple(summaries),
        daily_rows=tuple(target_days),
        leave_facts=tuple(leaves_in_period),
        makeup_facts=tuple(makeups_in_period),
        overtime_facts=tuple(overtime_in_period),
        source_counts=dict(source_counts),
        warnings=tuple(issues),
        approval_bindings={
            key: tuple(value) for key, value in approval_bindings.items()
        },
    )


def _summarize(
    *,
    company_id: str,
    target_days: list[AttendanceDay],
    all_days: list[AttendanceDay],
    profiles: dict[str, EmployeeProfile],
    leaves: list[LeaveFact],
    makeups: list[MakeupFact],
    overtime: list[OvertimeFact],
) -> list[PersonSummary]:
    by_employee: dict[str, list[AttendanceDay]] = defaultdict(list)
    for day in target_days:
        by_employee[day.employee_id].append(day)
    leaves_by_employee: dict[str, list[LeaveFact]] = defaultdict(list)
    for item in leaves:
        leaves_by_employee[item.employee_id].append(item)
    makeups_by_employee: dict[str, list[MakeupFact]] = defaultdict(list)
    for item in makeups:
        makeups_by_employee[item.employee_id].append(item)
    clock_dates: dict[str, set[date]] = defaultdict(set)
    for day in all_days:
        if _has_clock_time(day.start_time) or _has_clock_time(day.end_time):
            clock_dates[day.employee_id].add(day.work_date)
    home_office: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    approved_weekend: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in overtime:
        if not _is_rest_day_type(item.day_type):
            continue
        approved_weekend[item.employee_id] += item.hours
        if (
            item.start_at is not None
            and item.start_at.date() not in clock_dates[item.employee_id]
        ):
            home_office[item.employee_id] += item.hours

    summaries: list[PersonSummary] = []
    for employee_id, days in by_employee.items():
        profile = profiles.get(employee_id)
        latest = max(days, key=lambda item: item.work_date)
        api_overtime = _optional_sum(
            item.metrics.get("overtime_total") for item in days
        )
        policy = overtime_policy_for(
            profile.job_title if profile else "",
            latest.department,
            latest.name,
        )
        daily_after_18 = _optional_sum(
            calculate_day_policy_overtime(
                policy,
                start_time=item.start_time,
                start_result=item.start_result,
                end_time=item.end_time,
                end_result=item.end_result,
                source_overtime_missing=item.metrics.get("overtime_total") is None,
            )
            for item in days
            if item.work_date.weekday() < 5
        )
        approval_weekend = approved_weekend.get(employee_id)
        if api_overtime is not None:
            counted_overtime = api_overtime
            overtime_source = "feishu_api"
        elif daily_after_18 is not None or approval_weekend is not None:
            counted_overtime = sum(
                (
                    value
                    for value in (daily_after_18, approval_weekend)
                    if value is not None
                ),
                Decimal("0"),
            )
            overtime_source = "daily_clock_plus_approval"
        else:
            counted_overtime = None
            overtime_source = "unavailable"
        summary = PersonSummary(
            company_id=company_id,
            employee_id=employee_id,
            name=(profile.name if profile else latest.name),
            department=latest.department,
            job_title=(profile.job_title if profile else ""),
            resigned=bool(profile.resigned if profile else False),
            attendance_days=sum(
                1
                for item in days
                if item.actual_hours is not None and item.actual_hours > 0
            ),
            expected_hours=_optional_sum(item.expected_hours for item in days),
            actual_hours=_optional_sum(item.actual_hours for item in days),
            overtime_hours=counted_overtime,
            daily_after_18_overtime_hours=daily_after_18,
            approved_weekend_overtime_hours=approval_weekend,
            overtime_calculation_source=overtime_source,
            rest_day_overtime_hours=_optional_sum(
                item.metrics.get("rest_day_overtime") for item in days
            ),
            holiday_overtime_hours=_optional_sum(
                item.metrics.get("holiday_overtime") for item in days
            ),
            paid_overtime_hours=_optional_sum(
                item.metrics.get("paid_overtime") for item in days
            ),
            comp_overtime_hours=_optional_sum(
                item.metrics.get("comp_overtime") for item in days
            ),
            home_office_overtime_hours=home_office.get(employee_id),
            makeup_count=len(makeups_by_employee[employee_id]),
        )
        _apply_late(summary, days)
        _apply_leave(summary, leaves_by_employee[employee_id])
        if summary.overtime_hours is None:
            summary.warning_codes.append("overtime_metric_unavailable")
        summaries.append(summary)
    return sorted(summaries, key=lambda item: (item.department, item.name, item.employee_id))


def _apply_late(summary: PersonSummary, days: list[AttendanceDay]) -> None:
    for day in days:
        minutes = calculate_late_minutes(day.start_time, day.start_result)
        if minutes > 0:
            summary.late_count += 1
            summary.late_minutes += minutes
    summary.late_deduction_hours = calculate_late_deduction_hours(summary.late_minutes)


def _apply_leave(summary: PersonSummary, facts: list[LeaveFact]) -> None:
    for item in facts:
        key = item.category
        if key == "other":
            key = f"other:{item.leave_type}"
        summary.leave_hours[key] = (
            summary.leave_hours.get(key, Decimal("0")) + item.counted_hours
        )


def _leave_overlaps(item: LeaveFact, period: PeriodWindow) -> bool:
    if item.start_at is None or item.end_at is None:
        return False
    start = item.start_at.date()
    end = item.end_at.date()
    return start <= period.end_date and end >= period.start_date


def _overtime_in_period(item: OvertimeFact, period: PeriodWindow) -> bool:
    if item.start_at is None:
        return False
    return period.start_date <= item.start_at.date() <= period.end_date


def _is_rest_day_type(value: str) -> bool:
    normalized = value.strip().lower()
    return any(
        token in normalized
        for token in ("休息日", "节假日", "rest day", "restday", "holiday")
    )


def _has_clock_time(value: str) -> bool:
    return bool(value and value.strip() not in {"-", "--"})


def _optional_sum(values: Iterable[Decimal | None]) -> Decimal | None:
    present = [value for value in values if value is not None]
    return sum(present, Decimal("0")) if present else None


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _first_nonempty(*values: Any) -> str:
    for value in values:
        text = _text(value)
        if text:
            return text
    return ""


def _metric_value(datas: list[dict[str, Any]], titles: tuple[str, ...]) -> Decimal | None:
    for title in titles:
        for item in datas:
            if str(item.get("title") or "").strip() == title:
                return parse_decimal(item.get("value"))
    return None
