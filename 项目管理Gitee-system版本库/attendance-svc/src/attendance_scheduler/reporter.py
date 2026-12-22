from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from .calendar_service import column_number
from .models import Assignment, DataBundle, ValidationIssue
from .xlsx_utils import RawXlsxReader, sha256_file


def _alternate_path(path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return path.with_name(f"{path.stem}_{timestamp}{path.suffix}")


def _write_json(path: Path, payload: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        return path
    except PermissionError:
        alternate = _alternate_path(path)
        with alternate.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        return alternate


def write_validation_report(
    path: Path,
    issues: list[ValidationIssue],
) -> None:
    _write_json(
        path,
        {
            "summary": {
                "errors": sum(issue.severity == "ERROR" for issue in issues),
                "warnings": sum(issue.severity == "WARNING" for issue in issues),
                "info": sum(issue.severity == "INFO" for issue in issues),
            },
            "issues": [issue.model_dump(mode="json") for issue in issues],
        },
    )


def write_validation_summary(path: Path, issues: list[ValidationIssue]) -> None:
    counts = Counter(issue.severity for issue in issues)
    lines = [
        "# Validation summary",
        "",
        f"- Errors: {counts.get('ERROR', 0)}",
        f"- Warnings: {counts.get('WARNING', 0)}",
        f"- Info: {counts.get('INFO', 0)}",
        "",
    ]
    if issues:
        lines.extend(["| Severity | Code | Entity | Date | Message |", "| --- | --- | --- | --- | --- |"])
        for issue in issues:
            lines.append(
                "| {severity} | {code} | {entity} | {date} | {message} |".format(
                    severity=issue.severity,
                    code=issue.code,
                    entity=issue.entity_id or "",
                    date=issue.work_date or "",
                    message=issue.message.replace("|", "\\|"),
                )
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_preview(
    bundle: DataBundle,
    assignments: list[Assignment],
    output_root: Path,
    month: str,
) -> tuple[Path, Path]:
    employee_by_id = {
        employee.employee_id: employee
        for employee in bundle.employees.employees
    }
    shift_by_code = {shift.shift_code: shift for shift in bundle.shifts.shifts}
    preview_dir = output_root / month / "preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for assignment in sorted(
        assignments,
        key=lambda item: (item.employee_id, item.work_date),
    ):
        employee = employee_by_id[assignment.employee_id]
        shift = shift_by_code.get(assignment.shift_code or "")
        rows.append(
            {
                "employee_id": employee.employee_id,
                "uid": employee.uid or "",
                "open_id": employee.open_id or "",
                "feishu_user_id": employee.feishu_user_id or "",
                "name": employee.name,
                "template_name_text": employee.template_name_text,
                "company": employee.company_id,
                "department": employee.company_department_text,
                "template_id": assignment.attendance_template_id or "",
                "attendance_group_type": assignment.attendance_group_type or "",
                "schedule_group": assignment.schedule_group or "",
                "rule_profile": assignment.rule_profile,
                "date": assignment.work_date.isoformat(),
                "week_type": assignment.week_type or "",
                "cell_state": assignment.cell_state,
                "shift_code": assignment.shift_code or "",
                "shift_category": assignment.shift_category or "",
                "shift_display_name": shift.display_name if shift else "",
                "export_value": assignment.export_value or "",
                "day_source": assignment.day_source,
                "holiday": assignment.holiday_code or "",
                "override_id": assignment.override_id or "",
            }
        )

    json_path = preview_dir / "排班预览.json"
    csv_path = preview_dir / "排班预览.csv"
    try:
        actual_json_path = _write_json(json_path, {"month": month, "assignments": rows})
        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else [])
            if rows:
                writer.writeheader()
                writer.writerows(rows)
        return csv_path, actual_json_path
    except PermissionError:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = preview_dir / f"排班预览_{timestamp}.csv"
        json_path = preview_dir / f"排班预览_{timestamp}.json"
        actual_json_path = _write_json(json_path, {"month": month, "assignments": rows})
        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else [])
            if rows:
                writer.writeheader()
                writer.writerows(rows)
        return csv_path, actual_json_path


def write_run_manifest(
    path: Path,
    bundle: DataBundle,
    month: str,
    assignments: list[Assignment],
    issues: list[ValidationIssue],
    output_files: list[Path],
    comparison: dict | None = None,
) -> None:
    payload = {
        "month": month,
        "source_version": bundle.employees.source_version,
        "source_manifest": bundle.source_manifest,
        "rule_anchor_monday": (
            bundle.rules.week_pattern.anchor_monday.isoformat()
        ),
        "calendar_version": bundle.holidays.calendar_version,
        "assignment_count": len(assignments),
        "employees_scheduled": len({item.employee_id for item in assignments}),
        "schedule_groups": dict(
            Counter(
                item.schedule_group or "UNKNOWN"
                for item in assignments
            )
        ),
        "shift_categories": dict(
            Counter(
                item.shift_category or "UNKNOWN"
                for item in assignments
            )
        ),
        "error_count": sum(issue.severity == "ERROR" for issue in issues),
        "warning_count": sum(issue.severity == "WARNING" for issue in issues),
        "comparison": comparison or {},
        "output_files": [
            {
                "path": str(path),
                "size": path.stat().st_size if path.exists() else 0,
            }
            for path in output_files
        ],
    }
    _write_json(path, payload)


def write_export_manifest(
    path: Path,
    month: str,
    output_files: list[Path],
) -> None:
    _write_json(
        path,
        {
            "month": month,
            "files": [
                {
                    "path": str(file),
                    "size": file.stat().st_size,
                    "sha256": sha256_file(file),
                }
                for file in output_files
            ],
        },
    )


def compare_against_reference(
    bundle: DataBundle,
    assignments: list[Assignment],
    project_root: Path,
    output_path: Path,
) -> dict:
    employee_by_id = {
        employee.employee_id: employee
        for employee in bundle.employees.employees
    }
    rows: list[dict] = []
    summary_by_template: dict[str, dict] = {}

    for template in bundle.templates.templates:
        source = project_root / template.template_path
        if not source.exists():
            continue
        sheet = RawXlsxReader(source).read_sheet(template.layout.main_sheet)
        uid_rows = {
            cells.get(1, "").strip(): row_number
            for row_number, cells in sheet.items()
            if row_number >= template.layout.data_start_row
            and cells.get(1, "").strip()
        }
        members = [
            employee
            for employee in bundle.employees.employees
            if employee.attendance_template_id == template.template_id
            and employee.schedule_status == "SCHEDULABLE"
        ]
        matched = 0
        mismatched = 0
        missing_reference = 0
        date_start = column_number(template.layout.date_start_column)
        date_columns: dict = {}
        for column, value in sheet.get(template.layout.header_row, {}).items():
            if column < date_start or not value:
                continue
            first_line = value.splitlines()[0]
            try:
                date_columns[datetime.strptime(first_line, "%Y/%m/%d").date()] = column
            except ValueError:
                continue
        for employee in members:
            if not employee.uid:
                continue
            reference_row = uid_rows.get(employee.uid)
            if reference_row is None:
                missing_reference += 1
                rows.append(
                    {
                        "template_id": template.template_id,
                        "employee_id": employee.employee_id,
                        "uid": employee.uid,
                        "name": employee.name,
                        "date": "",
                        "generated": "",
                        "reference": "",
                        "difference_type": "MISSING_REFERENCE",
                        "note": "UID row not found in source template",
                    }
                )
                continue
            employee_assignments = sorted(
                (
                    item
                    for item in assignments
                    if item.employee_id == employee.employee_id
                ),
                key=lambda item: item.work_date,
            )
            for assignment in employee_assignments:
                column = date_columns.get(assignment.work_date)
                if column is None:
                    continue
                reference_value = sheet.get(reference_row, {}).get(column, "")
                generated_value = assignment.export_value or ""
                if generated_value == reference_value:
                    matched += 1
                    continue
                mismatched += 1
                rows.append(
                    {
                        "template_id": template.template_id,
                        "employee_id": employee.employee_id,
                        "uid": employee.uid,
                        "name": employee.name,
                        "date": assignment.work_date.isoformat(),
                        "generated": generated_value,
                        "reference": reference_value,
                        "difference_type": (
                            "MISSING_REFERENCE"
                            if reference_value == ""
                            else "RULE_DIFF"
                        ),
                        "note": assignment.day_source,
                    }
                )
        summary_by_template[template.template_id] = {
            "members": len(members),
            "reference_dates": len(date_columns),
            "matched_cells": matched,
            "mismatched_cells": mismatched,
            "missing_reference_rows": missing_reference,
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "template_id",
        "employee_id",
        "uid",
        "name",
        "date",
        "generated",
        "reference",
        "difference_type",
        "note",
    ]
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "templates": summary_by_template,
        "total_matched_cells": sum(
            item["matched_cells"] for item in summary_by_template.values()
        ),
        "total_mismatched_cells": len(rows),
    }
    _write_json(output_path.with_suffix(".json"), summary)
    return summary
