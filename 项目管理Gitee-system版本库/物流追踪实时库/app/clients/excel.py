"""Excel 读取（防腐层）：把表格现实翻译成领域字段，缺列/坏文件都显式告警。"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.logging_setup import get_logger

logger = get_logger("logistics.excel")

FIELD_ALIASES: dict[str, str] = {
    "品名": "product_name",
    "product_name": "product_name",
    "ASIN": "asin",
    "asin": "asin",
    "货件单号": "shipment_id",
    "shipment_id": "shipment_id",
    "发货量": "quantity",
    "quantity": "quantity",
    "物流渠道": "channel",
    "channel": "channel",
    "跟踪编号": "tracking_numbers",
    "tracking_numbers": "tracking_numbers",
    "开船时间": "sailing_date",
    "sailing_date": "sailing_date",
    "预计到港时间": "eta_date",
    "eta_date": "eta_date",
    "是否查验": "inspection",
    "inspection": "inspection",
}

REQUIRED_FIELDS = ("asin", "shipment_id")
_TIMESTAMP_PATTERN = re.compile(r"_(\d{8})_(\d{6})\.xlsx$")


class ExcelReadError(RuntimeError):
    """文件损坏或无法作为 workbook 打开。"""


@dataclass
class SheetReadResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


class ExcelWorkbookReader:
    """按领域字段读取物流表；缺列、空表、坏文件都产生 warning 而不是静默 0 行。"""

    def file_timestamp(self, path: Path) -> dt.datetime:
        """文件名尾部 `_YYYYMMDD_HHMMSS` 优先，取不到回落文件修改时间。"""
        matched = _TIMESTAMP_PATTERN.search(path.name)
        if matched:
            try:
                return dt.datetime.strptime(matched.group(1) + matched.group(2), "%Y%m%d%H%M%S")
            except ValueError:
                logger.warning("文件名时间戳无法解析，改用文件修改时间：%s", path.name)
        return dt.datetime.fromtimestamp(path.stat().st_mtime)

    def read(self, path: Path) -> SheetReadResult:
        try:
            workbook: Workbook = load_workbook(path, read_only=True, data_only=True)
        except Exception as exc:
            raise ExcelReadError(f"文件无法打开（可能损坏）：{exc}") from exc

        result = SheetReadResult()
        try:
            for worksheet in workbook.worksheets:
                sheet_result = self._read_sheet(path, worksheet)
                result.rows.extend(sheet_result.rows)
                result.warnings.extend(sheet_result.warnings)
        finally:
            workbook.close()

        if not result.rows and not result.warnings:
            result.warnings.append("文件没有任何可识别数据行")
        return result

    def _read_sheet(self, path: Path, worksheet: Worksheet) -> SheetReadResult:
        result = SheetReadResult()
        rows = worksheet.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            result.warnings.append(f"工作表[{worksheet.title}]为空")
            return result

        mapping: dict[int, str] = {}
        for index, column in enumerate(header):
            if column is None:
                continue
            name = str(column).strip()
            if name in FIELD_ALIASES:
                mapping[index] = FIELD_ALIASES[name]

        missing = [item for item in REQUIRED_FIELDS if item not in mapping.values()]
        if missing:
            result.warnings.append(
                f"工作表[{worksheet.title}]表头缺少必需列（{','.join(missing)}），该表被跳过"
            )
            logger.warning(
                "表头不含必需列，跳过工作表：file=%s sheet=%s header=%s",
                path.name,
                worksheet.title,
                [str(c)[:12] for c in header if c is not None][:12],
            )
            return result

        columns = {field_name: index for index, field_name in mapping.items()}
        for row in rows:
            record = self._row_to_record(row, columns)
            if record is None:
                continue
            result.rows.append(record)
        return result

    @staticmethod
    def _row_to_record(row: Iterable[Any], columns: dict[str, int]) -> dict[str, Any] | None:
        values = list(row)

        def pick(field_name: str) -> Any:
            index = columns.get(field_name)
            if index is None or index >= len(values):
                return None
            return values[index]

        asin = _clean(pick("asin")).upper()
        shipment_id = _clean(pick("shipment_id"))
        if not asin or not shipment_id:
            return None
        return {
            "product_name": _clean(pick("product_name")),
            "asin": asin,
            "shipment_id": shipment_id,
            "quantity": _clean(pick("quantity")),
            "channel": _clean(pick("channel")),
            "tracking_numbers": _clean(pick("tracking_numbers")),
            "sailing_date": _clean(pick("sailing_date")) or None,
            "eta_date": _clean(pick("eta_date")) or None,
            "inspection": _clean(pick("inspection")),
        }


__all__ = ["FIELD_ALIASES", "REQUIRED_FIELDS", "ExcelReadError", "ExcelWorkbookReader", "SheetReadResult"]
