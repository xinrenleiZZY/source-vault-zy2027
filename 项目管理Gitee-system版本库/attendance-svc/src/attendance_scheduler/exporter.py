from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from .calendar_service import column_letter, date_header, month_days
from .models import Assignment, DataBundle, ExportTemplate
from .xlsx_utils import RawXlsxReader, patch_xlsx_cells


def _safe_filename(value: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", value).strip()


class FeishuTemplateExporter:
    def __init__(self, bundle: DataBundle, project_root: Path):
        self.bundle = bundle
        self.project_root = project_root
        self.companies = {
            company.company_id: company for company in bundle.companies.companies
        }

    def export_month(
        self,
        month: str,
        assignments: list[Assignment],
        output_root: Path,
        company_id: str | None = None,
        template_id: str | None = None,
        force: bool = False,
    ) -> list[Path]:
        days = month_days(month)
        employees_by_id = {
            employee.employee_id: employee
            for employee in self.bundle.employees.employees
        }
        assignment_map = {
            (assignment.employee_id, assignment.work_date): assignment
            for assignment in assignments
        }
        exported: list[Path] = []

        for template in self.bundle.templates.templates:
            if company_id and template.company_id != company_id:
                continue
            if template_id and template.template_id != template_id:
                continue
            members = [
                employee
                for employee in self.bundle.employees.employees
                if employee.attendance_template_id == template.template_id
                and employee.schedule_status == "SCHEDULABLE"
            ]
            if not members:
                continue
            path = self.export_template(
                template,
                month,
                days,
                members,
                assignment_map,
                output_root,
                force=force,
            )
            exported.append(path)
        return exported

    def export_template(
        self,
        template: ExportTemplate,
        month: str,
        days: list[date],
        members: list,
        assignment_map: dict[tuple[str, date], Assignment],
        output_root: Path,
        force: bool = False,
    ) -> Path:
        source = self.project_root / template.template_path
        reader = RawXlsxReader(source)
        rows = reader.read_sheet(template.layout.main_sheet)
        company = self.companies[template.company_id]
        safe_group = _safe_filename(template.attendance_group_type)
        destination = (
            output_root
            / month
            / "xlsx"
            / company.short_name
            / f"{company.short_name}_{safe_group}_{month.replace('-', '')}.xlsx"
        )
        if destination.exists() and not force:
            raise FileExistsError(
                f"{destination} exists; use --force to replace the generated file"
            )

        date_start_column = ord(template.layout.date_start_column.upper()) - ord("A") + 1
        template_date_columns = sorted(
            column
            for column, value in rows.get(template.layout.header_row, {}).items()
            if column >= date_start_column and value
        )
        max_column = max(
            template_date_columns
            + [date_start_column + len(days) - 1]
        )

        updates: dict[str, str | None] = {}
        for index, work_date in enumerate(days):
            column = date_start_column + index
            updates[f"{column_letter(column)}{template.layout.header_row}"] = date_header(
                work_date
            )
        for column in range(date_start_column + len(days), max_column + 1):
            updates[f"{column_letter(column)}{template.layout.header_row}"] = None

        uid_rows: dict[str, int] = {}
        employee_by_uid = {
            employee.uid: employee
            for employee in self.bundle.employees.employees
            if employee.uid
        }
        for row_number, cells in rows.items():
            if row_number < template.layout.data_start_row:
                continue
            uid = cells.get(1, "").strip()
            if uid:
                if uid in uid_rows:
                    raise ValueError(f"duplicate UID {uid} in template")
                uid_rows[uid] = row_number
                employee = employee_by_uid.get(uid)
                if employee:
                    updates[
                        f"{template.layout.name_column}{row_number}"
                    ] = employee.template_name_text
            for column in range(date_start_column, max_column + 1):
                updates[f"{column_letter(column)}{row_number}"] = None

        member_uids = {member.uid for member in members if member.uid}
        errors: list[str] = []
        for member in members:
            if not member.uid:
                errors.append(f"{member.employee_id}: missing UID")
                continue
            row_number = uid_rows.get(member.uid)
            if row_number is None:
                errors.append(f"{member.employee_id}: UID row not found in template")
                continue
            for index, work_date in enumerate(days):
                assignment = assignment_map.get((member.employee_id, work_date))
                if assignment is None:
                    errors.append(
                        f"{member.employee_id}: missing assignment for {work_date}"
                    )
                    continue
                if assignment.cell_state == "ERROR":
                    errors.append(
                        f"{member.employee_id}: ERROR assignment for {work_date}"
                    )
                    continue
                value = assignment.export_value if assignment.cell_state != "NOT_IN_GROUP" else None
                column = date_start_column + index
                updates[f"{column_letter(column)}{row_number}"] = value

        if errors:
            raise ValueError("; ".join(errors[:20]))

        try:
            patch_xlsx_cells(
                source,
                destination,
                template.layout.main_sheet,
                updates,
            )
        except PermissionError:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            destination = destination.with_name(
                f"{destination.stem}_{timestamp}{destination.suffix}"
            )
            patch_xlsx_cells(
                source,
                destination,
                template.layout.main_sheet,
                updates,
            )
        self._verify_export(
            destination,
            template,
            days,
            members,
            assignment_map,
        )
        return destination

    @staticmethod
    def _verify_export(
        path: Path,
        template: ExportTemplate,
        days: list[date],
        members: list,
        assignment_map: dict[tuple[str, date], Assignment],
    ) -> None:
        reader = RawXlsxReader(path)
        rows = reader.read_sheet(template.layout.main_sheet)
        date_start_column = ord(template.layout.date_start_column.upper()) - ord("A") + 1
        uid_to_row = {
            cells.get(1, "").strip(): row
            for row, cells in rows.items()
            if row >= template.layout.data_start_row and cells.get(1, "").strip()
        }
        for index, work_date in enumerate(days):
            header = rows[template.layout.header_row].get(date_start_column + index, "")
            if header != date_header(work_date):
                raise ValueError(
                    f"verification failed: header mismatch for {work_date}: {header!r}"
                )
        for member in members:
            if not member.uid:
                continue
            row = uid_to_row.get(member.uid)
            if not row:
                raise ValueError(f"verification failed: UID {member.uid} not in output")
            for index, work_date in enumerate(days):
                assignment = assignment_map[(member.employee_id, work_date)]
                actual = rows.get(row, {}).get(date_start_column + index, "")
                expected = assignment.export_value or ""
                if assignment.cell_state == "NOT_IN_GROUP":
                    expected = ""
                if actual != expected:
                    raise ValueError(
                        f"verification failed: {member.employee_id} {work_date}: "
                        f"{actual!r} != {expected!r}"
                    )
