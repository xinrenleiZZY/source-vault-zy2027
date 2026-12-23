from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import load_workbook

from .export import TEMPLATE_PATH, build_summary_workbook
from .export_batch import EXPORT_SHEETS
from .models import WorktimeReport

SUMMARY_COLUMNS = [
    "序号", "职务", "姓名", "加班时长", "周末加班", "忘打卡", "迟到",
    "需要扣加班时长（小时）", "病假时长", "年假时长", "事假时长",
    "产假/陪产假/产检假", "亲情关怀假期", "丧假", "婚假", "培训加班", "新年调休",
]
GAPS_COLUMNS = ["分类", "项目", "状态", "说明", "处理建议"]
SHEET_LABELS = {**EXPORT_SHEETS, "full": "完整工作簿"}


@dataclass(frozen=True, slots=True)
class WorktimeSheetData:
    key: str
    label: str
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "columns": list(self.columns),
            "rows": [list(row) for row in self.rows],
            "row_count": len(self.rows),
        }


def build_worktime_sheets(report: WorktimeReport) -> list[WorktimeSheetData]:
    workbook = load_workbook(BytesIO(build_summary_workbook([report])), data_only=False)
    result: list[WorktimeSheetData] = []
    for key in EXPORT_SHEETS:
        label = EXPORT_SHEETS[key]
        if key == "summary":
            title = f"{report.period.start_date.year}年{report.period.start_date.month}月汇总"
            source = workbook[title]
            rows = []
            for index, row_index in enumerate(range(3, source.max_row), start=1):
                values = [source.cell(row_index, column).value for column in range(1, 18)]
                if not values[1] and not values[2]:
                    continue
                rows.append(tuple([index, *values[1:17]]))
            result.append(
                WorktimeSheetData(
                    key=key,
                    label=label,
                    columns=tuple(SUMMARY_COLUMNS),
                    rows=tuple(rows),
                )
            )
            continue
        source = workbook[label]
        columns = _resolved_headers(source)
        rows = tuple(
            tuple(_plain(cell.value) for cell in row)
            for row in source.iter_rows(
                min_row=2,
                max_row=source.max_row,
                max_col=len(columns),
            )
            if any(cell.value not in (None, "") for cell in row)
        )
        result.append(
            WorktimeSheetData(
                key=key,
                label=label,
                columns=tuple(columns),
                rows=rows,
            )
        )
    return result


def worktime_sheet_definitions() -> list[dict[str, Any]]:
    template = load_workbook(TEMPLATE_PATH, read_only=False)
    definitions = []
    for key in EXPORT_SHEETS:
        label = EXPORT_SHEETS[key]
        if key == "summary":
            columns = SUMMARY_COLUMNS
        elif key == "gaps":
            columns = GAPS_COLUMNS
        else:
            columns = _resolved_headers(template[label])
        definitions.append(
            {
                "key": key,
                "label": label,
                "columns": columns,
            }
        )
    return definitions


def _resolved_headers(sheet) -> list[str]:
    headers: list[str] = []
    for column in range(1, sheet.max_column + 1):
        value = sheet.cell(1, column).value
        if value is None:
            for merged in sheet.merged_cells.ranges:
                if (
                    merged.min_row <= 1 <= merged.max_row
                    and merged.min_col <= column <= merged.max_col
                ):
                    value = sheet.cell(merged.min_row, merged.min_col).value
                    break
        headers.append(str(value or f"列{column}"))
    return headers


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral() else float(value)
    return value
