from __future__ import annotations

from datetime import date, datetime, timezone

from attendance_scheduler.models import (
    AppConfig,
    Assignment,
    Company,
    CompanyDocument,
    DataBundle,
    Department,
    DepartmentDocument,
    Employee,
    EmployeeDocument,
    EmployeeRulePeriod,
    HolidayDay,
    HolidayDocument,
    ManualOverride,
    OverrideDocument,
    RuleDocument,
    RuleProfile,
    Shift,
    ShiftDocument,
    TemplateDocument,
    WeekPattern,
)
from attendance_scheduler.rule_engine import ScheduleEngine


def make_bundle(
    profile_code: str,
    fixed_shift: str,
    *,
    holidays: list[HolidayDay] | None = None,
    overrides: list[ManualOverride] | None = None,
    profile_override: RuleProfile | None = None,
    employee_rule_periods: list[EmployeeRulePeriod] | None = None,
) -> DataBundle:
    config = AppConfig(
        schema_version="1.0",
        timezone="Asia/Shanghai",
        week_start="MONDAY",
        cycle_anchor_monday=date(2026, 12, 7),
        default_mode="DRY_RUN",
        output_root="outputs",
        template_root="templates/feishu",
        strict_validation=True,
    )
    companies = CompanyDocument(
        schema_version="1.0",
        companies=[
            Company(
                company_id="C_TEST",
                name="Test Co",
                short_name="Test",
                status="ACTIVE",
            )
        ],
    )
    departments = DepartmentDocument(
        schema_version="1.0",
        departments=[
            Department(
                department_id="D_TEST",
                company_id="C_TEST",
                name="Test Dept",
                department_path="Test Co-Test Dept",
                status="ACTIVE",
            )
        ],
    )
    profile_map = {
        "OFFICE_A": (
            "OFFICE_CYCLE",
            "A_SHIFT",
            1,
            None,
            None,
        ),
        "OFFICE_B": (
            "OFFICE_CYCLE",
            "B_SHIFT",
            0,
            None,
            None,
        ),
        "WAREHOUSE_FLOOR": (
            "WEEKLY_REST",
            "WAREHOUSE_SHIFT",
            0,
            "SUNDAY",
            None,
        ),
        "JIT_SUN_MON": (
            "WEEKLY_PARITY_REST",
            "JIT_DUTY_SHIFT",
            0,
            "SUNDAY",
            "MONDAY",
        ),
        "JIT_SAT_FRI": (
            "WEEKLY_PARITY_REST",
            "JIT_DUTY_SHIFT",
            0,
            "SATURDAY",
            "FRIDAY",
        ),
    }
    if profile_override:
        profile = profile_override
    else:
        mode, profile_shift, phase, rest_weekday, extra_rest = profile_map[
            profile_code
        ]
        profile = RuleProfile(
            profile_code=profile_code,
            mode=mode,
            attendance_group_type=(
                "SPECIAL"
                if profile_code.startswith("JIT")
                else "WAREHOUSE_BASIC"
                if profile_code == "WAREHOUSE_FLOOR"
                else "NORMAL_AB"
            ),
            schedule_group=(
                "SPECIAL_SHIFT"
                if profile_code.startswith("JIT")
                else "NORMAL_SHIFT"
            ),
            fixed_shift_code=profile_shift,
            phase_offset=phase,
            rest_weekday=rest_weekday,
            extra_rest_weekday=extra_rest,
            extra_rest_week_parity=1 if profile_code == "JIT_SUN_MON" else 0,
        )
    employees = EmployeeDocument(
        schema_version="1.0",
        source_version="test",
        employees=[
            Employee(
                employee_id="EMP_TEST",
                uid="0000000000000000001",
                employee_no=None,
                name="Test Person",
                company_id="C_TEST",
                department_id="D_TEST",
                company_department_text="Test Co-Test Dept",
                template_name_text="Test Person",
                source_shift=fixed_shift,
                actual_shift_category=fixed_shift,
                rule_profile=profile_code,
                fixed_shift_code=fixed_shift,
                attendance_template_id="TPL_TEST",
                attendance_group_type=(
                    "SPECIAL"
                    if profile_code.startswith("JIT")
                    else "WAREHOUSE_BASIC"
                    if profile_code == "WAREHOUSE_FLOOR"
                    else "NORMAL_AB"
                ),
                schedule_group=(
                    "SPECIAL_SHIFT"
                    if profile_code.startswith("JIT")
                    else "NORMAL_SHIFT"
                ),
                schedule_status="SCHEDULABLE",
                status="ACTIVE",
                effective_from=date(2026, 12, 1),
                rule_periods=employee_rule_periods or [],
            )
        ],
    )
    shifts = ShiftDocument(
        schema_version="1.0",
        shifts=[
            Shift(
                shift_code="A_SHIFT",
                template_name="A班",
                display_name="A班",
                scopes=["OFFICE"],
            ),
            Shift(
                shift_code="B_SHIFT",
                template_name="B班",
                display_name="B班",
                scopes=["OFFICE"],
            ),
            Shift(
                shift_code="WAREHOUSE_SHIFT",
                template_name="仓库",
                display_name="仓库",
                scopes=["WAREHOUSE_BASIC"],
            ),
            Shift(
                shift_code="JIT_DUTY_SHIFT",
                template_name="JIT值班",
                display_name="JIT值班",
                category="SPECIAL",
                scopes=["OFFICE"],
            ),
            Shift(
                shift_code="NORMAL_REST",
                template_name="休息",
                display_name="正常休息",
                category="REST",
                is_rest=True,
                scopes=["ALL"],
            ),
            Shift(
                shift_code="COMP_REST",
                template_name="休息",
                display_name="调休",
                category="REST",
                is_rest=True,
                scopes=["ALL"],
            ),
        ],
    )
    rules = RuleDocument(
        schema_version="1.0",
        week_pattern=WeekPattern(
            week_start="MONDAY",
            anchor_monday=date(2026, 12, 7),
            week_types=["DOUBLE_REST_WEEK", "SINGLE_REST_WEEK"],
        ),
        rule_profiles=[profile],
    )
    holiday_document = HolidayDocument(
        schema_version="1.0",
        calendar_version="test",
        days=holidays or [],
    )
    override_document = OverrideDocument(
        schema_version="1.0",
        overrides=overrides or [],
    )
    return DataBundle(
        config=config,
        companies=companies,
        departments=departments,
        employees=employees,
        shifts=shifts,
        rules=rules,
        holidays=holiday_document,
        overrides=override_document,
        templates=TemplateDocument(schema_version="1.0", templates=[]),
        source_manifest={},
    )


def assignment_at(
    assignments: list[Assignment],
    work_date: date,
) -> Assignment:
    return next(item for item in assignments if item.work_date == work_date)


def test_office_a_phase():
    assignments, issues = ScheduleEngine(make_bundle("OFFICE_A", "A_SHIFT")).generate(
        "2026-12"
    )
    assert not issues
    assert assignment_at(assignments, date(2026, 12, 5)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 5)).shift_category == "REST"
    assert assignment_at(assignments, date(2026, 12, 5)).export_value == "休息"
    assert assignment_at(assignments, date(2026, 12, 12)).export_value == "A班"
    assert assignment_at(assignments, date(2026, 12, 12)).shift_category == "NORMAL"
    assert assignment_at(assignments, date(2026, 12, 19)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 26)).export_value == "A班"


def test_office_b_phase():
    assignments, issues = ScheduleEngine(make_bundle("OFFICE_B", "B_SHIFT")).generate(
        "2026-12"
    )
    assert not issues
    assert assignment_at(assignments, date(2026, 12, 5)).export_value == "B班"
    assert assignment_at(assignments, date(2026, 12, 12)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 19)).export_value == "B班"
    assert assignment_at(assignments, date(2026, 12, 26)).cell_state == "REST"


def test_phase_is_continuous_across_year():
    assignments, issues = ScheduleEngine(make_bundle("OFFICE_A", "A_SHIFT")).generate(
        "2027-01"
    )
    assert not issues
    assert assignment_at(assignments, date(2027, 1, 2)).cell_state == "REST"
    assert assignment_at(assignments, date(2027, 1, 9)).export_value == "A班"
    assert assignment_at(assignments, date(2027, 1, 16)).cell_state == "REST"
    assert assignment_at(assignments, date(2027, 1, 23)).export_value == "A班"


def test_warehouse_rests_every_sunday():
    assignments, issues = ScheduleEngine(
        make_bundle("WAREHOUSE_FLOOR", "WAREHOUSE_SHIFT")
    ).generate("2026-12")
    assert not issues
    for item in assignments:
        expected = "REST" if item.work_date.weekday() == 6 else "SHIFT"
        assert item.cell_state == expected
        assert item.shift_category == ("REST" if expected == "REST" else "NORMAL")


def test_jit_sun_mon_sequence():
    assignments, issues = ScheduleEngine(
        make_bundle("JIT_SUN_MON", "JIT_DUTY_SHIFT")
    ).generate("2026-12")
    assert not issues
    assert assignment_at(assignments, date(2026, 12, 7)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 7)).shift_category == "SPECIAL"
    assert assignment_at(assignments, date(2026, 12, 14)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 21)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 28)).cell_state == "REST"


def test_jit_sat_fri_sequence():
    assignments, issues = ScheduleEngine(
        make_bundle("JIT_SAT_FRI", "JIT_DUTY_SHIFT")
    ).generate("2026-12")
    assert not issues
    assert assignment_at(assignments, date(2026, 12, 11)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 18)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 25)).cell_state == "REST"


def test_holiday_and_override_priority():
    holiday = HolidayDay(
        date=date(2026, 12, 1),
        day_type="STATUTORY_HOLIDAY",
        name="Test Holiday",
    )
    override = ManualOverride(
        override_id="OVR_1",
        employee_id="EMP_TEST",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 2),
        target_shift_code="COMP_REST",
        reason="test",
        status="APPROVED",
        created_by="TEST",
        created_at=datetime(2026, 11, 27, tzinfo=timezone.utc),
    )
    assignments, issues = ScheduleEngine(
        make_bundle(
            "OFFICE_A",
            "A_SHIFT",
            holidays=[holiday],
            overrides=[override],
        )
    ).generate("2026-12")
    assert not issues
    assert assignment_at(assignments, date(2026, 12, 1)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 2)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 2)).shift_category == "REST"
    assert assignment_at(assignments, date(2026, 12, 2)).shift_code == "COMP_REST"
    assert assignment_at(assignments, date(2026, 12, 2)).day_source == "MANUAL_OVERRIDE"


def test_weekly_pattern_supports_fixed_double_rest():
    profile = RuleProfile(
        profile_code="FIXED_DOUBLE",
        mode="WEEKLY_PATTERN",
        attendance_group_type="NORMAL_AB",
        fixed_shift_code="A_SHIFT",
        rest_weekdays=["SATURDAY", "SUNDAY"],
    )
    assignments, issues = ScheduleEngine(
        make_bundle("FIXED_DOUBLE", "A_SHIFT", profile_override=profile)
    ).generate("2026-12")

    assert not issues
    assert assignment_at(assignments, date(2026, 12, 4)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 5)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 6)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 7)).cell_state == "SHIFT"


def test_weekly_pattern_supports_specific_rest_weekdays():
    profile = RuleProfile(
        profile_code="TUE_THU_REST",
        mode="WEEKLY_PATTERN",
        attendance_group_type="NORMAL_AB",
        fixed_shift_code="A_SHIFT",
        rest_weekdays=["TUESDAY", "THURSDAY"],
    )
    assignments, issues = ScheduleEngine(
        make_bundle("TUE_THU_REST", "A_SHIFT", profile_override=profile)
    ).generate("2026-12")

    assert not issues
    assert assignment_at(assignments, date(2026, 12, 1)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 2)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 3)).cell_state == "REST"


def test_arbitrary_cycle_pattern():
    profile = RuleProfile(
        profile_code="THREE_DAY_CYCLE",
        mode="CYCLE_PATTERN",
        attendance_group_type="SPECIAL",
        schedule_group="SPECIAL_SHIFT",
        fixed_shift_code="A_SHIFT",
        cycle_anchor_date=date(2026, 12, 1),
        cycle_days=["WORK", "WORK", "REST"],
    )
    assignments, issues = ScheduleEngine(
        make_bundle(
            "THREE_DAY_CYCLE",
            "A_SHIFT",
            profile_override=profile,
        )
    ).generate("2026-12")

    assert not issues
    assert assignment_at(assignments, date(2026, 12, 1)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 2)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 3)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 4)).cell_state == "SHIFT"
    assert assignment_at(assignments, date(2026, 12, 6)).cell_state == "REST"


def test_company_special_dates_override_statutory_holiday():
    profile = RuleProfile(
        profile_code="SPECIAL_DATES",
        mode="DEFAULT_WORKDAY",
        attendance_group_type="NORMAL_AB",
        fixed_shift_code="A_SHIFT",
        explicit_work_dates=[date(2026, 12, 1)],
        explicit_rest_dates=[date(2026, 12, 2)],
    )
    holiday = HolidayDay(
        date=date(2026, 12, 1),
        day_type="STATUTORY_HOLIDAY",
        name="Test Holiday",
    )
    assignments, issues = ScheduleEngine(
        make_bundle(
            "SPECIAL_DATES",
            "A_SHIFT",
            profile_override=profile,
            holidays=[holiday],
        )
    ).generate("2026-12")

    assert not issues
    assert assignment_at(assignments, date(2026, 12, 1)).cell_state == "SHIFT"
    assert (
        assignment_at(assignments, date(2026, 12, 1)).day_source
        == "COMPANY_SPECIAL_OVERRIDE"
    )
    assert assignment_at(assignments, date(2026, 12, 2)).cell_state == "REST"
    assert assignment_at(assignments, date(2026, 12, 3)).cell_state == "SHIFT"


def test_manual_override_has_highest_priority():
    profile = RuleProfile(
        profile_code="SPECIAL_DATES",
        mode="DEFAULT_WORKDAY",
        attendance_group_type="NORMAL_AB",
        fixed_shift_code="A_SHIFT",
        explicit_rest_dates=[date(2026, 12, 3)],
    )
    holiday = HolidayDay(
        date=date(2026, 12, 3),
        day_type="STATUTORY_HOLIDAY",
        name="Test Holiday",
    )
    override = ManualOverride(
        override_id="OVR_PRIORITY",
        employee_id="EMP_TEST",
        date_from=date(2026, 12, 3),
        date_to=date(2026, 12, 3),
        target_shift_code="A_SHIFT",
        reason="confirmed holiday work",
        status="APPROVED",
        created_by="TEST",
        created_at=datetime(2026, 11, 27, tzinfo=timezone.utc),
        allow_holiday_work=True,
    )
    assignments, issues = ScheduleEngine(
        make_bundle(
            "SPECIAL_DATES",
            "A_SHIFT",
            profile_override=profile,
            holidays=[holiday],
            overrides=[override],
        )
    ).generate("2026-12")

    assert not issues
    result = assignment_at(assignments, date(2026, 12, 3))
    assert result.cell_state == "SHIFT"
    assert result.day_source == "MANUAL_OVERRIDE"
    assert result.override_id == "OVR_PRIORITY"


def test_employee_rule_period_switches_after_transfer():
    periods = [
        EmployeeRulePeriod(
            rule_profile="OFFICE_A",
            effective_from=date(2026, 12, 1),
            effective_to=date(2026, 12, 15),
            fixed_shift_code="A_SHIFT",
            reason="开发A组",
        ),
        EmployeeRulePeriod(
            rule_profile="OFFICE_B",
            effective_from=date(2026, 12, 16),
            fixed_shift_code="B_SHIFT",
            reason="调岗到开发B组",
        ),
    ]
    bundle = make_bundle(
        "OFFICE_A",
        "A_SHIFT",
        employee_rule_periods=periods,
    )
    bundle.rules.rule_profiles.append(
        RuleProfile(
            profile_code="OFFICE_B",
            mode="OFFICE_CYCLE",
            attendance_group_type="NORMAL_AB",
            fixed_shift_code="B_SHIFT",
            phase_offset=0,
            sunday="NORMAL_REST",
            saturday_rule="REST_ON_DOUBLE_REST_WEEK",
        )
    )
    assignments, issues = ScheduleEngine(bundle).generate("2026-12")

    assert not issues
    assert assignment_at(assignments, date(2026, 12, 15)).rule_profile == "OFFICE_A"
    assert assignment_at(assignments, date(2026, 12, 16)).rule_profile == "OFFICE_B"
    assert assignment_at(assignments, date(2026, 12, 16)).shift_code == "B_SHIFT"
