from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .models import Assignment, DataBundle, ValidationIssue
from .xlsx_utils import RawXlsxReader, sha256_file


def validate_bundle(
    bundle: DataBundle,
    project_root: Path,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    company_ids = {company.company_id for company in bundle.companies.companies}
    department_ids = {
        department.department_id for department in bundle.departments.departments
    }
    profile_ids = {profile.profile_code for profile in bundle.rules.rule_profiles}
    shift_ids = {shift.shift_code for shift in bundle.shifts.shifts}
    template_ids = {
        template.template_id for template in bundle.templates.templates
    }
    company_by_id = {
        company.company_id: company for company in bundle.companies.companies
    }
    department_by_id = {
        department.department_id: department
        for department in bundle.departments.departments
    }
    shift_by_id = {shift.shift_code: shift for shift in bundle.shifts.shifts}
    template_by_id = {
        template.template_id: template for template in bundle.templates.templates
    }

    for label, values in (
        ("company", [company.company_id for company in bundle.companies.companies]),
        (
            "department",
            [department.department_id for department in bundle.departments.departments],
        ),
        ("employee", [employee.employee_id for employee in bundle.employees.employees]),
        ("shift", [shift.shift_code for shift in bundle.shifts.shifts]),
        ("profile", [profile.profile_code for profile in bundle.rules.rule_profiles]),
        ("template", [template.template_id for template in bundle.templates.templates]),
    ):
        duplicates = [value for value, count in Counter(values).items() if count > 1]
        if duplicates:
            issues.append(
                ValidationIssue(
                    code="E002",
                    severity="ERROR",
                    message=f"duplicate {label} IDs: {duplicates}",
                )
            )

    identities = [
        (employee.uid, employee.name)
        for employee in bundle.employees.employees
        if employee.uid is not None
    ]
    duplicate_identities = [
        value for value, count in Counter(identities).items() if count > 1
    ]
    if duplicate_identities:
        issues.append(
            ValidationIssue(
                code="E002",
                severity="ERROR",
                message=f"duplicate UID+name identities: {duplicate_identities}",
            )
        )
    uid_names: dict[str, set[str]] = defaultdict(set)
    for employee in bundle.employees.employees:
        if employee.uid:
            uid_names[employee.uid].add(employee.name)
    for uid, names in uid_names.items():
        if len(names) > 1:
            issues.append(
                ValidationIssue(
                    code="E006",
                    severity="ERROR",
                    message=f"UID {uid} is associated with multiple names: {sorted(names)}",
                )
            )
    open_ids = [
        employee.open_id
        for employee in bundle.employees.employees
        if employee.open_id is not None
    ]
    duplicate_open_ids = [
        value for value, count in Counter(open_ids).items() if count > 1
    ]
    if duplicate_open_ids:
        issues.append(
            ValidationIssue(
                code="E006",
                severity="ERROR",
                message=f"duplicate open_ids: {duplicate_open_ids}",
            )
        )

    for employee in bundle.employees.employees:
        if employee.company_id not in company_ids:
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"unknown company {employee.company_id}",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    field="company_id",
                )
            )
        if employee.department_id not in department_ids:
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"unknown department {employee.department_id}",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    field="department_id",
                )
            )
        if employee.rule_profile not in profile_ids:
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"unknown rule profile {employee.rule_profile}",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    field="rule_profile",
                )
            )
        if not employee.template_name_text.strip():
            issues.append(
                ValidationIssue(
                    code="E012",
                    severity="ERROR",
                    message="template display name is empty",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    field="template_name_text",
                )
            )
        if (
            employee.fixed_shift_code is not None
            and employee.fixed_shift_code not in shift_ids
        ):
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"unknown shift {employee.fixed_shift_code}",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    field="fixed_shift_code",
                )
            )
        if employee.fixed_shift_code:
            fixed_shift = shift_by_id.get(employee.fixed_shift_code)
            if fixed_shift and not fixed_shift.is_rest:
                expected_category = (
                    "NORMAL"
                    if employee.schedule_group == "NORMAL_SHIFT"
                    else "SPECIAL"
                )
                if fixed_shift.category != expected_category:
                    issues.append(
                        ValidationIssue(
                            code="E011",
                            severity="ERROR",
                            message=(
                                f"shift category {fixed_shift.category} does not "
                                f"match schedule group {employee.schedule_group}"
                            ),
                            entity_type="employee",
                            entity_id=employee.employee_id,
                            field="fixed_shift_code",
                        )
                    )
        if employee.attendance_template_id is not None:
            if employee.attendance_template_id not in template_ids:
                issues.append(
                    ValidationIssue(
                        code="E003",
                        severity="ERROR",
                        message=(
                            f"unknown attendance template "
                            f"{employee.attendance_template_id}"
                        ),
                        entity_type="employee",
                        entity_id=employee.employee_id,
                        field="attendance_template_id",
                    )
                )
            if not employee.uid:
                issues.append(
                    ValidationIssue(
                        code="E006",
                        severity="ERROR",
                        message="employee is in an attendance template but has no UID",
                        entity_type="employee",
                        entity_id=employee.employee_id,
                        field="uid",
                    )
                )
        elif employee.schedule_status == "SCHEDULABLE":
            issues.append(
                ValidationIssue(
                    code="E004",
                    severity="ERROR",
                    message="schedulable employee has no attendance template",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                )
            )
        else:
            issues.append(
                ValidationIssue(
                    code="W001",
                    severity="WARNING",
                    message="employee has no active group in the December baseline",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                )
            )

        if employee.schedule_status == "PENDING_RULE":
            issues.append(
                ValidationIssue(
                    code="E009",
                    severity="ERROR",
                    message="employee has unresolved special rules",
                    entity_type="employee",
                    entity_id=employee.employee_id,
                    template_id=employee.attendance_template_id,
                )
            )

    employees_by_template: dict[str, list] = defaultdict(list)
    for employee in bundle.employees.employees:
        if employee.attendance_template_id:
            employees_by_template[employee.attendance_template_id].append(employee)

    for template in bundle.templates.templates:
        template_path = project_root / template.template_path
        if not template_path.exists():
            issues.append(
                ValidationIssue(
                    code="E010",
                    severity="ERROR",
                    message=f"template not found: {template.template_path}",
                    entity_type="template",
                    entity_id=template.template_id,
                    template_id=template.template_id,
                )
            )
            continue
        actual_hash = sha256_file(template_path)
        if actual_hash != template.template_sha256:
            issues.append(
                ValidationIssue(
                    code="E010",
                    severity="ERROR",
                    message="template hash does not match manifest",
                    entity_type="template",
                    entity_id=template.template_id,
                    template_id=template.template_id,
                )
            )
        try:
            rows = RawXlsxReader(template_path).read_sheet(template.layout.main_sheet)
        except Exception as exc:
            issues.append(
                ValidationIssue(
                    code="E010",
                    severity="ERROR",
                    message=f"cannot read template: {exc}",
                    entity_type="template",
                    entity_id=template.template_id,
                    template_id=template.template_id,
                )
            )
            continue
        title = rows.get(1, {}).get(1, "")
        if title != template.title:
            issues.append(
                ValidationIssue(
                    code="E010",
                    severity="ERROR",
                    message=f"template title changed: {title!r}",
                    entity_type="template",
                    entity_id=template.template_id,
                    template_id=template.template_id,
                )
            )
        header = rows.get(template.layout.header_row, {})
        header_dates = [
            value
            for column, value in header.items()
            if column >= 5 and value
        ]
        if not header_dates:
            issues.append(
                ValidationIssue(
                    code="E007",
                    severity="ERROR",
                    message="template has no date header",
                    entity_type="template",
                    entity_id=template.template_id,
                    template_id=template.template_id,
                )
            )

        if "休息" not in template.allowed_values:
            issues.append(
                ValidationIssue(
                    code="E008",
                    severity="ERROR",
                    message="template allowed values do not include 休息",
                    entity_type="template",
                    entity_id=template.template_id,
                    template_id=template.template_id,
                )
            )
        allowed = set(template.allowed_values)
        for employee in employees_by_template.get(template.template_id, []):
            shift = shift_by_id.get(employee.fixed_shift_code or "")
            if shift and not shift.is_rest and shift.template_name not in allowed:
                issues.append(
                    ValidationIssue(
                        code="E008",
                        severity="ERROR",
                        message=(
                            f"shift {shift.template_name!r} is not allowed by "
                            f"{template.template_id}"
                        ),
                        entity_type="employee",
                        entity_id=employee.employee_id,
                        template_id=template.template_id,
                    )
                )

    for profile in bundle.rules.rule_profiles:
        if profile.fixed_shift_code and profile.fixed_shift_code not in shift_ids:
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"profile {profile.profile_code} references unknown shift",
                    entity_type="profile",
                    entity_id=profile.profile_code,
                )
            )

    for department in bundle.departments.departments:
        if department.company_id not in company_by_id:
            issues.append(
                ValidationIssue(
                    code="E003",
                    severity="ERROR",
                    message=f"department {department.department_id} has unknown company",
                    entity_type="department",
                    entity_id=department.department_id,
                )
            )

    return issues


def validate_assignments(
    bundle: DataBundle,
    assignments: list[Assignment],
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    employee_by_id = {
        employee.employee_id: employee for employee in bundle.employees.employees
    }
    template_by_id = {
        template.template_id: template for template in bundle.templates.templates
    }
    shift_by_id = {shift.shift_code: shift for shift in bundle.shifts.shifts}

    by_employee: dict[str, list[Assignment]] = defaultdict(list)
    for assignment in assignments:
        by_employee[assignment.employee_id].append(assignment)
        employee = employee_by_id[assignment.employee_id]
        template_id = employee.attendance_template_id
        if assignment.cell_state == "ERROR":
            issues.append(
                ValidationIssue(
                    code="E101",
                    severity="ERROR",
                    message="assignment has ERROR state",
                    entity_type="employee",
                    entity_id=assignment.employee_id,
                    work_date=assignment.work_date,
                    template_id=template_id,
                )
            )
        if template_id:
            template = template_by_id.get(template_id)
            if template and assignment.export_value:
                if assignment.export_value not in template.allowed_values:
                    issues.append(
                        ValidationIssue(
                            code="E108",
                            severity="ERROR",
                            message=(
                                f"generated value {assignment.export_value!r} is not "
                                "allowed by template"
                            ),
                            entity_type="employee",
                            entity_id=assignment.employee_id,
                            work_date=assignment.work_date,
                            template_id=template_id,
                        )
                    )
        if assignment.shift_code and assignment.shift_code not in {
            "NORMAL_REST",
            "COMP_REST",
        }:
            if assignment.shift_code not in shift_by_id:
                issues.append(
                    ValidationIssue(
                        code="E003",
                        severity="ERROR",
                        message=f"unknown generated shift {assignment.shift_code}",
                        entity_type="employee",
                        entity_id=assignment.employee_id,
                        work_date=assignment.work_date,
                    )
                )

    for employee in bundle.employees.employees:
        if employee.rule_profile != "WAREHOUSE_FLOOR":
            continue
        employee_assignments = by_employee.get(employee.employee_id, [])
        if not employee_assignments:
            continue
        by_week: dict[tuple[int, int], list[Assignment]] = defaultdict(list)
        for assignment in employee_assignments:
            iso_year, iso_week, _ = assignment.work_date.isocalendar()
            by_week[(iso_year, iso_week)].append(assignment)
        for (year, week), week_assignments in by_week.items():
            if len(week_assignments) != 7:
                continue
            has_override = any(
                item.day_source != "BASE_RULE" for item in week_assignments
            )
            if has_override:
                continue
            rest_count = sum(item.cell_state == "REST" for item in week_assignments)
            if rest_count != 1:
                issues.append(
                    ValidationIssue(
                        code="E102",
                        severity="ERROR",
                        message=(
                            f"warehouse week {year}-W{week} has {rest_count} rest "
                            "days instead of 1"
                        ),
                        entity_type="employee",
                        entity_id=employee.employee_id,
                        work_date=week_assignments[0].work_date,
                        template_id=employee.attendance_template_id,
                    )
                )

    return issues


def has_errors(issues: list[ValidationIssue]) -> bool:
    return any(issue.severity == "ERROR" for issue in issues)
