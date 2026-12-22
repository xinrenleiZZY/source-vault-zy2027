from __future__ import annotations

from collections import defaultdict
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .models import DailySchedule, EmployeeSnapshot, ShiftSnapshot
from .planner import month_days

WEEKDAY_LABELS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
NOTE_TEXT = (
    "注意：\n"
    "1. 时间必须严格按照现有格式，否则无法识别到考勤后台。\n"
    "2. 灰色单元格表示员工当日不在此考勤组，无法修改排班。\n"
    "3. UID 是唯一标识，请不要随意修改，否则将导致记录无法识别"
)

THIN_BORDER = Border(
    left=Side(style="thin", color="CECECE"),
    right=Side(style="thin", color="CECECE"),
    top=Side(style="thin", color="CECECE"),
    bottom=Side(style="thin", color="CECECE"),
)


def _date_header(work_date: date) -> str:
    return (
        f"{work_date.year}/{work_date.month}/{work_date.day}\n"
        f"{WEEKDAY_LABELS[work_date.weekday()]}"
    )


def _shift_window(rules: dict) -> tuple[str, str]:
    punch_rules = rules.get("punch_time_rule")
    if isinstance(punch_rules, list) and punch_rules:
        first = punch_rules[0] if isinstance(punch_rules[0], dict) else {}
        return str(first.get("on_time") or ""), str(first.get("off_time") or "")
    return str(rules.get("on_time") or ""), str(rules.get("off_time") or "")


def _shift_rest_text(rules: dict) -> str:
    rest_rules = rules.get("rest_time_rule")
    if not isinstance(rest_rules, list):
        return ""
    values = []
    for item in rest_rules:
        if not isinstance(item, dict):
            continue
        start = str(item.get("rest_begin_time") or "")
        end = str(item.get("rest_end_time") or "")
        if start and end:
            values.append(f"{start} ~ {end}")
    return "、".join(values)


def _shift_summary(shifts: list[ShiftSnapshot]) -> str:
    parts = []
    for shift in sorted(shifts, key=lambda item: item.shift_name):
        on_time, off_time = _shift_window(shift.rules or {})
        window = f"{on_time} ~ {off_time}" if on_time and off_time else "未配置时间"
        parts.append(f"{shift.shift_name}: {window}")
    parts.append("休息:当天休息")
    return "班次信息:      " + ";   ".join(parts) + "。"


def _style_merged_row(sheet, row: int, last_column: int, style: dict) -> None:
    for column in range(1, last_column + 1):
        cell = sheet.cell(row=row, column=column)
        cell.fill = style["fill"]
        cell.font = style["font"]
        cell.alignment = style["alignment"]
        cell.border = THIN_BORDER
    sheet.merge_cells(
        start_row=row,
        start_column=1,
        end_row=row,
        end_column=last_column,
    )


def build_feishu_general_workbook(
    *,
    months: list[str],
    company_name: str,
    employees: list[EmployeeSnapshot],
    schedules: list[DailySchedule],
    shifts: list[ShiftSnapshot],
) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)

    shift_by_id = {item.shift_id: item for item in shifts}
    employee_by_id = {
        item.attendance_employee_id: item for item in employees
    }
    schedule_by_month: dict[str, list[DailySchedule]] = defaultdict(list)
    for item in schedules:
        schedule_by_month[item.work_date.isoformat()[:7]].append(item)

    title_fill = PatternFill("solid", fgColor="3A445D")
    note_fill = PatternFill("solid", fgColor="FEEFEF")
    info_fill = PatternFill("solid", fgColor="FEF9EB")
    header_fill = PatternFill("solid", fgColor="E0E1E4")
    title_style = {
        "fill": title_fill,
        "font": Font(name="SimHei", size=20, bold=True, color="FFFFFF"),
        "alignment": Alignment(horizontal="left", vertical="center"),
    }
    note_style = {
        "fill": note_fill,
        "font": Font(name="SimHei", size=14, color="FF0000"),
        "alignment": Alignment(
            horizontal="left",
            vertical="center",
            wrap_text=True,
        ),
    }
    info_style = {
        "fill": info_fill,
        "font": Font(name="SimHei", size=14, color="2B2F36"),
        "alignment": Alignment(
            horizontal="left",
            vertical="center",
            wrap_text=True,
        ),
    }
    header_font = Font(name="SimHei", size=12, bold=True, color="2B2F36")
    header_alignment = Alignment(
        horizontal="center",
        vertical="center",
        wrap_text=True,
    )
    body_font = Font(name="SimSun", size=12, color="000000")
    body_alignment = Alignment(horizontal="left", vertical="center")

    used_shift_ids: set[str] = set()
    for month in months:
        month_rows = schedule_by_month.get(month, [])
        employee_ids = sorted(
            {item.attendance_employee_id for item in month_rows},
            key=lambda employee_id: (
                employee_by_id[employee_id].department_name
                or employee_by_id[employee_id].department_id
                or "",
                employee_by_id[employee_id].employee_name,
                employee_id,
            )
            if employee_id in employee_by_id
            else ("", employee_id, employee_id),
        )
        row_map = {
            (item.attendance_employee_id, item.work_date): item
            for item in month_rows
        }
        days = month_days(month)
        last_column = 4 + len(days)
        last_column_letter = get_column_letter(last_column)
        sheet = workbook.create_sheet(month)
        sheet.sheet_view.showGridLines = True
        sheet.column_dimensions["A"].width = 20
        sheet.column_dimensions["B"].width = 20
        for column in range(3, last_column + 1):
            sheet.column_dimensions[get_column_letter(column)].width = 14

        sheet.cell(1, 1, f"{company_name}考勤排班表")
        sheet.row_dimensions[1].height = 45
        _style_merged_row(sheet, 1, last_column, title_style)

        sheet.cell(2, 1, NOTE_TEXT)
        sheet.row_dimensions[2].height = 120
        _style_merged_row(sheet, 2, last_column, note_style)

        month_shift_ids = {
            item.shift_id
            for item in month_rows
            if item.day_state != "REST" and item.shift_id != "0"
        }
        used_shift_ids.update(month_shift_ids)
        month_shifts = [
            shift_by_id[shift_id]
            for shift_id in month_shift_ids
            if shift_id in shift_by_id
        ]
        sheet.cell(3, 1, _shift_summary(month_shifts))
        sheet.row_dimensions[3].height = 38
        _style_merged_row(sheet, 3, last_column, info_style)

        headers = ["UID", "部门", "工号", "姓名"] + [
            _date_header(day) for day in days
        ]
        for column, value in enumerate(headers, start=1):
            cell = sheet.cell(4, column, value)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment
            cell.border = THIN_BORDER
        sheet.row_dimensions[4].height = 35

        row_number = 5
        for employee_id in employee_ids:
            employee = employee_by_id[employee_id]
            values = [
                employee.attendance_employee_id,
                employee.department_name or employee.department_id or "",
                employee.employee_no or "",
                employee.employee_name,
            ]
            for day in days:
                item = row_map.get((employee_id, day))
                if not item:
                    values.append("")
                elif item.day_state == "REST" or item.shift_id == "0":
                    values.append("休息")
                else:
                    shift = shift_by_id.get(item.shift_id)
                    values.append(
                        shift.shift_name if shift else item.shift_id
                    )
            for column, value in enumerate(values, start=1):
                cell = sheet.cell(row_number, column, value)
                cell.font = body_font
                cell.alignment = body_alignment
            row_number += 1

    used_shifts = [
        shift_by_id[shift_id]
        for shift_id in used_shift_ids
        if shift_id in shift_by_id
    ]
    shift_choices = [item.shift_name for item in sorted(
        used_shifts, key=lambda item: item.shift_name
    )] + ["休息"]
    legend = workbook.create_sheet("sheet2")
    legend.append(["班次", "日期类型", "班次详情"])
    for shift in sorted(used_shifts, key=lambda item: item.shift_name):
        on_time, off_time = _shift_window(shift.rules or {})
        detail_lines = []
        if on_time and off_time:
            detail_lines.append(f"班次时段: {on_time} ~ {off_time}")
        rest_text = _shift_rest_text(shift.rules or {})
        if rest_text:
            detail_lines.append(f"休息时段: {rest_text}")
        legend.append([shift.shift_name, "工作日", "\n".join(detail_lines)])
    legend.append(["休息", None, None])
    legend.column_dimensions["C"].width = 80
    for row in range(2, len(shift_choices) + 1):
        legend.row_dimensions[row].height = 50
        legend.cell(row, 3).alignment = Alignment(
            vertical="center",
            wrap_text=True,
        )
        legend.cell(row, 3).border = THIN_BORDER

    for month in months:
        sheet = workbook[month]
        days = month_days(month)
        last_column = get_column_letter(4 + len(days))
        validation = DataValidation(
            type="list",
            formula1=f"sheet2!$A$2:$A${len(shift_choices) + 1}",
            allow_blank=False,
            showErrorMessage=False,
            showInputMessage=False,
        )
        sheet.add_data_validation(validation)
        validation.add(f"E5:{last_column}{max(5, sheet.max_row)}")

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
