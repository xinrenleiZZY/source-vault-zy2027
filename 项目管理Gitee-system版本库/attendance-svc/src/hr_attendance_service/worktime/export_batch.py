from __future__ import annotations

from io import BytesIO
from typing import Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .export import (
    TEMPLATE_PATH,
    _apply_thin_black_border,
    _style_body,
    build_summary_workbook,
)
from .models import WorktimeReport

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(name="宋体", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="宋体", size=10)

EXPORT_SHEETS = {
    "summary": "月度汇总",
    "daily": "日度考勤",
    "overtime": "加班",
    "makeup": "补卡",
    "leave": "请假",
    "late": "迟到",
    "leave_summary": "请假汇总",
    "late_summary": "迟到汇总",
    "makeup_summary": "补卡汇总",
    "gaps": "权限与缺口",
}
FULL_EXPORT_SHEETS = (
    "daily",
    "summary",
    "overtime",
    "makeup",
    "leave",
    "late",
    "leave_summary",
    "late_summary",
    "makeup_summary",
    "gaps",
)
THIN_BLACK_BORDER = Border(
    left=Side(style="thin", color="FF000000"),
    right=Side(style="thin", color="FF000000"),
    top=Side(style="thin", color="FF000000"),
    bottom=Side(style="thin", color="FF000000"),
)

SUMMARY_HEADERS = [
    "公司", "序号", "职务", "姓名", "加班时长", "周末加班", "忘打卡", "迟到",
    "需要扣加班时长（小时）", "病假时长", "年假时长", "事假时长", "产假/陪产假/产检假",
    "亲情关怀假期", "丧假", "婚假", "培训加班", "新年调休",
]


def build_export_workbook(
    reports: Iterable[WorktimeReport],
    sheet_key: str = "full",
) -> bytes:
    report_list = list(reports)
    if not report_list:
        raise ValueError("at least one worktime report is required")
    if sheet_key != "full" and sheet_key not in EXPORT_SHEETS:
        raise ValueError(f"unsupported worktime export sheet: {sheet_key}")
    if len(report_list) == 1:
        content = build_summary_workbook(report_list)
        if sheet_key == "full":
            return content
        return _single_sheet(content, report_list[0], sheet_key)
    keys = list(FULL_EXPORT_SHEETS) if sheet_key == "full" else [sheet_key]
    return _multi_company_workbook(report_list, keys)


def build_workbook_from_sheets(
    company_name: str,
    period_start,
    sheets: dict[str, dict],
    sheet_key: str = "full",
) -> bytes:
    if sheet_key != "full" and sheet_key not in EXPORT_SHEETS:
        raise ValueError(f"unsupported worktime export sheet: {sheet_key}")
    workbook = load_workbook(TEMPLATE_PATH)
    summary_title = f"{period_start.year}年{period_start.month}月汇总"
    summary = workbook["月汇总"]
    summary.title = summary_title
    summary_rows = sheets.get("summary", {}).get("rows", [])
    for row in summary_rows:
        summary.append(list(row))
    total_row = len(summary_rows) + 3
    summary.cell(total_row, 3, "总的加班时长")
    for column in (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 17):
        letter = get_column_letter(column)
        summary.cell(
            total_row,
            column,
            f"=SUM({letter}3:{letter}{max(total_row - 1, 3)})",
        )
    _style_body(summary, 3, total_row)
    _apply_thin_black_border(summary, total_row, 17)

    for key in FULL_EXPORT_SHEETS:
        if key == "summary":
            continue
        label = EXPORT_SHEETS[key]
        payload = sheets.get(key, {"columns": [], "rows": []})
        columns = payload.get("columns", [])
        rows = payload.get("rows", [])
        if key == "gaps":
            target = workbook.create_sheet(label)
            target.append(columns)
            for cell in target[1]:
                cell.fill = HEADER_FILL
                cell.font = HEADER_FONT
                cell.alignment = Alignment(
                    horizontal="center", vertical="center", wrap_text=True
                )
        else:
            target = workbook[label]
        for row in rows:
            target.append(list(row))
        if rows:
            _style_body(target, 2, target.max_row)
        if key == "gaps":
            for index, header in enumerate(columns, start=1):
                target.column_dimensions[get_column_letter(index)].width = min(
                    max(12, len(str(header)) + 4), 30
                )
            target.freeze_panes = "A2"
    if sheet_key != "full":
        source_title = summary_title if sheet_key == "summary" else EXPORT_SHEETS[sheet_key]
        for worksheet in list(workbook.worksheets):
            if worksheet.title != source_title:
                workbook.remove(worksheet)
        workbook[source_title].title = EXPORT_SHEETS[sheet_key]
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _single_sheet(
    content: bytes,
    report: WorktimeReport,
    sheet_key: str,
) -> bytes:
    workbook = load_workbook(BytesIO(content))
    source_title = (
        f"{report.period.start_date.year}年{report.period.start_date.month}月汇总"
        if sheet_key == "summary"
        else EXPORT_SHEETS[sheet_key]
    )
    for worksheet in list(workbook.worksheets):
        if worksheet.title != source_title:
            workbook.remove(worksheet)
    workbook[source_title].title = EXPORT_SHEETS[sheet_key]
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _multi_company_workbook(
    reports: list[WorktimeReport],
    sheet_keys: list[str],
) -> bytes:
    output_book = Workbook()
    output_book.remove(output_book.active)
    single_books = []
    for report in reports:
        single_books.append(
            (report, load_workbook(BytesIO(build_summary_workbook([report])), data_only=False))
        )
    for key in sheet_keys:
        target = output_book.create_sheet(EXPORT_SHEETS[key])
        if key == "summary":
            rows = _summary_rows(single_books)
            _append_table(target, SUMMARY_HEADERS, rows)
            continue
        headers: list[str] = []
        rows: list[list[object]] = []
        for report, book in single_books:
            source = book[EXPORT_SHEETS[key]]
            source_headers = [
                source.cell(1, column).value for column in range(1, source.max_column + 1)
            ]
            if not headers:
                headers = ["公司", *source_headers]
            for row_index in range(2, source.max_row + 1):
                values = [
                    source.cell(row_index, column).value
                    for column in range(1, source.max_column + 1)
                ]
                if any(value not in (None, "") for value in values):
                    rows.append([report.company_name, *values])
        _append_table(target, headers or ["公司"], rows)
    output = BytesIO()
    output_book.save(output)
    return output.getvalue()


def _summary_rows(single_books):
    rows: list[list[object]] = []
    for report, book in single_books:
        title = (
            f"{report.period.start_date.year}年"
            f"{report.period.start_date.month}月汇总"
        )
        source = book[title]
        serial = 0
        for row_index in range(3, source.max_row + 1):
            last = source.cell(row_index, 17).value if source.max_column >= 17 else None
            if source.cell(row_index, 3).value == "总的加班时长":
                break
            values = [
                source.cell(row_index, column).value
                for column in range(1, 18)
            ]
            if not values[2] and not values[1]:
                continue
            serial += 1
            rows.append([report.company_name, serial, *values[1:17]])
    return rows


def _append_table(sheet, headers: list[str], rows: list[list[object]]) -> None:
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.font = BODY_FONT
            cell.alignment = Alignment(vertical="center")
    for row in sheet.iter_rows(
        min_row=1,
        max_row=max(sheet.max_row, 1),
        max_col=len(headers),
    ):
        for cell in row:
            cell.border = THIN_BLACK_BORDER
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.row_dimensions[1].height = 28
    for index, header in enumerate(headers, start=1):
        width = max(12, min(30, len(str(header or "")) + 4))
        sheet.column_dimensions[get_column_letter(index)].width = width
