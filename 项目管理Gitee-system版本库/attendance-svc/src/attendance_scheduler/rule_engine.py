from __future__ import annotations

from collections import defaultdict
from datetime import date

from .calendar_service import month_days, week_index, week_type, weekday_code
from .models import (
    Assignment,
    DataBundle,
    Employee,
    EmployeeRulePeriod,
    ManualOverride,
    RuleProfile,
    Shift,
    ValidationIssue,
)


REST_SHIFT_CODE = "NORMAL_REST"


class ScheduleEngine:
    def __init__(self, bundle: DataBundle):
        self.bundle = bundle
        self.profiles = {
            profile.profile_code: profile for profile in bundle.rules.rule_profiles
        }
        self.shifts = {shift.shift_code: shift for shift in bundle.shifts.shifts}
        self.holidays = {day.date: day for day in bundle.holidays.days}
        self.overrides_by_employee: dict[str, list[ManualOverride]] = defaultdict(list)
        for override in bundle.overrides.overrides:
            self.overrides_by_employee[override.employee_id].append(override)

    def generate(self, month: str) -> tuple[list[Assignment], list[ValidationIssue]]:
        days = month_days(month)
        assignments: list[Assignment] = []
        issues: list[ValidationIssue] = []

        for employee in self.bundle.employees.employees:
            if employee.status != "ACTIVE":
                continue
            if employee.schedule_status == "UNASSIGNED":
                continue

            profile_codes = (
                {period.rule_profile for period in employee.rule_periods}
                if employee.rule_periods
                else {employee.rule_profile}
            )
            profile_entries = [
                (profile_code, self.profiles.get(profile_code))
                for profile_code in profile_codes
            ]
            profile_errors = False
            for profile_code, profile in profile_entries:
                if not profile:
                    issues.append(
                        ValidationIssue(
                            code="E003",
                            severity="ERROR",
                            message=f"missing rule profile {profile_code}",
                            entity_type="employee",
                            entity_id=employee.employee_id,
                        )
                    )
                    profile_errors = True
                elif profile.status != "ACTIVE" or profile.mode == "PENDING":
                    issues.append(
                        ValidationIssue(
                            code="E009",
                            severity="ERROR",
                            message=f"rule profile {profile.profile_code} is pending",
                            entity_type="employee",
                            entity_id=employee.employee_id,
                        )
                    )
                    profile_errors = True
                elif profile.shift_rotation == "ROTATING":
                    issues.append(
                        ValidationIssue(
                            code="E101",
                            severity="ERROR",
                            message="ROTATING shift mode is not implemented or confirmed",
                            entity_type="employee",
                            entity_id=employee.employee_id,
                        )
                    )
                    profile_errors = True
                else:
                    config_error = self._profile_config_error(profile)
                    if config_error:
                        issues.append(
                            ValidationIssue(
                                code="E110",
                                severity="ERROR",
                                message=config_error,
                                entity_type="employee",
                                entity_id=employee.employee_id,
                            )
                        )
                        profile_errors = True
            if profile_errors:
                continue

            missing_period_reported = False
            for work_date in days:
                if work_date < employee.effective_from:
                    continue
                if employee.effective_to and work_date > employee.effective_to:
                    continue

                period, selection_issue = self._select_rule_period(
                    employee,
                    work_date,
                )
                if selection_issue:
                    if not missing_period_reported:
                        issues.append(selection_issue)
                        missing_period_reported = True
                    continue

                profile_code = (
                    period.rule_profile if period else employee.rule_profile
                )
                profile = self.profiles[profile_code]
                if (
                    profile.effective_from
                    and work_date < profile.effective_from
                ) or (
                    profile.effective_to
                    and work_date > profile.effective_to
                ):
                    issues.append(
                        ValidationIssue(
                            code="E111",
                            severity="ERROR",
                            message=(
                                f"rule profile {profile.profile_code} is not "
                                f"effective on {work_date}"
                            ),
                            entity_type="employee",
                            entity_id=employee.employee_id,
                            work_date=work_date,
                        )
                    )
                    continue

                assignment, day_issues = self._assignment_for_day(
                    employee,
                    profile,
                    work_date,
                    period,
                )
                assignments.append(assignment)
                issues.extend(day_issues)

        return assignments, issues

    def _select_rule_period(
        self,
        employee: Employee,
        work_date: date,
    ) -> tuple[EmployeeRulePeriod | None, ValidationIssue | None]:
        if not employee.rule_periods:
            return None, None

        matches = [
            period
            for period in employee.rule_periods
            if period.effective_from <= work_date
            and (period.effective_to is None or work_date <= period.effective_to)
        ]
        if len(matches) == 1:
            return matches[0], None
        if not matches:
            return None, ValidationIssue(
                code="E109",
                severity="ERROR",
                message="no employee rule period covers this date",
                entity_type="employee",
                entity_id=employee.employee_id,
                work_date=work_date,
            )
        return None, ValidationIssue(
            code="E108",
            severity="ERROR",
            message="multiple employee rule periods cover this date",
            entity_type="employee",
            entity_id=employee.employee_id,
            work_date=work_date,
        )

    @staticmethod
    def _profile_config_error(profile: RuleProfile) -> str | None:
        if profile.mode == "WEEKLY_REST":
            if not profile.rest_weekday and not profile.rest_weekdays:
                return f"rule profile {profile.profile_code} has no rest weekday"
        if profile.mode == "WEEKLY_PATTERN":
            if not profile.rest_weekdays and not profile.work_weekdays:
                return f"rule profile {profile.profile_code} has no weekly pattern"
        if profile.mode == "CYCLE_PATTERN" and not profile.cycle_days:
            return f"rule profile {profile.profile_code} has no cycle days"
        if profile.mode == "EXPLICIT_REST_DATES":
            if not profile.explicit_rest_dates and not profile.explicit_work_dates:
                return (
                    f"rule profile {profile.profile_code} has no explicit "
                    "work/rest dates"
                )
        return None

    def _assignment_for_day(
        self,
        employee: Employee,
        profile: RuleProfile,
        work_date: date,
        period: EmployeeRulePeriod | None,
    ) -> tuple[Assignment, list[ValidationIssue]]:
        issues: list[ValidationIssue] = []
        base_shift_code, computed_week_type = self._base_shift(
            employee,
            profile,
            work_date,
            period,
        )
        shift_code = base_shift_code
        day_source = "BASE_RULE"
        holiday_code: str | None = None

        holiday = self.holidays.get(work_date)
        if holiday and self._holiday_applies(holiday.applies_to, employee):
            holiday_code = holiday.name
            if holiday.day_type == "STATUTORY_HOLIDAY":
                shift_code = REST_SHIFT_CODE
                day_source = "HOLIDAY_OVERRIDE"
            elif holiday.day_type == "COMPANY_HOLIDAY":
                shift_code = REST_SHIFT_CODE
                day_source = "COMPANY_SPECIAL_OVERRIDE"
            elif holiday.day_type == "MAKEUP_WORKDAY":
                shift_code = self._employee_fixed_shift(employee, profile, period)
                day_source = "MAKEUP_OVERRIDE"

        # Explicit company dates have higher priority than statutory holidays.
        if work_date in profile.explicit_rest_dates:
            shift_code = REST_SHIFT_CODE
            day_source = "COMPANY_SPECIAL_OVERRIDE"
        elif work_date in profile.explicit_work_dates:
            shift_code = self._employee_fixed_shift(employee, profile, period)
            day_source = "COMPANY_SPECIAL_OVERRIDE"

        override = self._find_override(employee.employee_id, work_date)
        if override:
            if (
                holiday
                and holiday.day_type in {"STATUTORY_HOLIDAY", "COMPANY_HOLIDAY"}
                and not override.allow_holiday_work
            ):
                issues.append(
                    ValidationIssue(
                        code="E106",
                        severity="ERROR",
                        message="manual override conflicts with a statutory/company holiday",
                        entity_type="employee",
                        entity_id=employee.employee_id,
                        work_date=work_date,
                    )
                )
            else:
                shift_code = override.target_shift_code
                day_source = "MANUAL_OVERRIDE"

        if shift_code == "REST":
            shift_code = REST_SHIFT_CODE
        shift = self.shifts.get(shift_code) if shift_code else None
        if not shift:
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"unknown shift code {shift_code}",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    work_date=work_date,
                )
            )
            return (
                Assignment(
                    employee_id=employee.employee_id,
                    work_date=work_date,
                    company_id=employee.company_id,
                    attendance_template_id=employee.attendance_template_id,
                    attendance_group_type=employee.attendance_group_type,
                    schedule_group=employee.schedule_group,
                    shift_category=None,
                    rule_profile=profile.profile_code,
                    shift_code=None,
                    cell_state="ERROR",
                    week_type=computed_week_type,
                    day_source="ERROR",
                    holiday_code=holiday_code,
                    override_id=override.override_id if override else None,
                ),
                issues,
            )

        if shift.is_rest:
            cell_state = "REST"
            export_value = shift.template_name
        else:
            cell_state = "SHIFT"
            export_value = shift.template_name

        if employee.attendance_template_id is None:
            cell_state = "NOT_IN_GROUP"
            export_value = None
            day_source = "NOT_IN_GROUP"

        return (
            Assignment(
                employee_id=employee.employee_id,
                work_date=work_date,
                company_id=employee.company_id,
                attendance_template_id=employee.attendance_template_id,
                attendance_group_type=employee.attendance_group_type,
                schedule_group=employee.schedule_group,
                shift_category=shift.category,
                rule_profile=profile.profile_code,
                shift_code=shift_code,
                cell_state=cell_state,
                week_type=computed_week_type,
                day_source=day_source,
                holiday_code=holiday_code,
                override_id=override.override_id if override else None,
                export_value=export_value,
            ),
            issues,
        )

    def _base_shift(
        self,
        employee: Employee,
        profile: RuleProfile,
        work_date: date,
        period: EmployeeRulePeriod | None,
    ) -> tuple[str, str | None]:
        weekday = work_date.weekday()
        anchor = self.bundle.rules.week_pattern.anchor_monday

        if profile.mode == "OFFICE_CYCLE":
            computed_type = week_type(work_date, anchor, profile.phase_offset)
            if weekday == 6:
                return REST_SHIFT_CODE, computed_type
            if weekday == 5:
                if computed_type == "DOUBLE_REST_WEEK":
                    return REST_SHIFT_CODE, computed_type
                return self._employee_fixed_shift(employee, profile, period), computed_type
            return self._employee_fixed_shift(employee, profile, period), computed_type

        if profile.mode == "WEEKLY_REST":
            rest_weekdays = set(profile.rest_weekdays)
            if profile.rest_weekday:
                rest_weekdays.add(profile.rest_weekday)
            if weekday_code(work_date) in rest_weekdays:
                return REST_SHIFT_CODE, None
            return self._employee_fixed_shift(employee, profile, period), None

        if profile.mode == "WEEKLY_PARITY_REST":
            if weekday_code(work_date) == profile.rest_weekday:
                return REST_SHIFT_CODE, None
            if profile.extra_rest_weekday and profile.extra_rest_week_parity is not None:
                if (
                    weekday_code(work_date) == profile.extra_rest_weekday
                    and week_index(work_date, anchor) % 2
                    == profile.extra_rest_week_parity
                ):
                    return REST_SHIFT_CODE, None
            return self._employee_fixed_shift(employee, profile, period), None

        if profile.mode == "WEEKLY_PATTERN":
            code = weekday_code(work_date)
            if profile.rest_weekdays and code in profile.rest_weekdays:
                return REST_SHIFT_CODE, None
            if profile.work_weekdays and code not in profile.work_weekdays:
                return REST_SHIFT_CODE, None
            return self._employee_fixed_shift(employee, profile, period), None

        if profile.mode == "CYCLE_PATTERN":
            cycle_anchor = profile.cycle_anchor_date or anchor
            cycle_index = (
                (work_date - cycle_anchor).days + profile.phase_offset
            ) % len(profile.cycle_days)
            if profile.cycle_days[cycle_index] == "REST":
                return REST_SHIFT_CODE, f"CYCLE_DAY_{cycle_index + 1}"
            return (
                self._employee_fixed_shift(employee, profile, period),
                f"CYCLE_DAY_{cycle_index + 1}",
            )

        if profile.mode == "EXPLICIT_REST_DATES":
            if work_date in profile.explicit_rest_dates:
                return REST_SHIFT_CODE, None
            return self._employee_fixed_shift(employee, profile, period), None

        if profile.mode == "DEFAULT_WORKDAY":
            return self._employee_fixed_shift(employee, profile, period), None

        return REST_SHIFT_CODE, None

    def _employee_fixed_shift(
        self,
        employee: Employee,
        profile: RuleProfile,
        period: EmployeeRulePeriod | None = None,
    ) -> str:
        return (
            (period.fixed_shift_code if period else None)
            or employee.fixed_shift_code
            or profile.fixed_shift_code
            or REST_SHIFT_CODE
        )

    @staticmethod
    def _holiday_applies(applies_to: list[str], employee: Employee) -> bool:
        return (
            "ALL" in applies_to
            or (employee.attendance_group_type or "") in applies_to
            or (employee.attendance_template_id or "") in applies_to
        )

    def _find_override(
        self,
        employee_id: str,
        work_date: date,
    ) -> ManualOverride | None:
        matches = [
            override
            for override in self.overrides_by_employee.get(employee_id, [])
            if override.status == "APPROVED"
            and override.date_from <= work_date <= override.date_to
        ]
        if len(matches) > 1:
            raise ValueError(
                f"multiple approved overrides for {employee_id} on {work_date}"
            )
        return matches[0] if matches else None
