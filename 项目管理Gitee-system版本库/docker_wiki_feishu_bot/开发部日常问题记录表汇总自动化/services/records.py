"""源表读取与解析（二维值 → `DailyRecord`）。

- 全量扫描并**跳过人员为空的行**（不假设行号连续）；
- 日期用 `utils.parse_day` 解析，解析不出的行**保留**（由检查逻辑报"日期无法识别"）；
- 保持**源表行序**（明细编号顺序依赖它）。
"""

from __future__ import annotations

import logging
from typing import Any

from clients import SheetClient
from config import (
    COL_BRIEF,
    COL_DATE,
    COL_HANDLING,
    COL_MODULE,
    COL_NEED_WEEKLY,
    COL_PERSON,
    COL_ROLE,
    COL_SOURCE,
)
from models import DailyRecord, short_name_of
from utils import multiline, parse_day, text_of


def _cell(row: list[Any], index: int) -> str:
    """安全取列（越界返回空串）。

    Args:
        row: 一行单元格。
        index: 0 基列号。

    Returns:
        归一化文本。
    """
    return text_of(row[index]) if index < len(row) else ""


class RecordService:
    """源表《日常问题记录》读取服务。

    Attributes:
        sheet_id: 源表页签 ID。
    """

    def __init__(
        self,
        sheets: SheetClient,
        sheet_id: str,
        scan_rows: int,
        logger: logging.Logger,
    ) -> None:
        self._sheets = sheets
        self._scan_rows = scan_rows
        self._log = logger
        self.sheet_id = sheet_id

    def load(self) -> list[DailyRecord]:
        """读取并解析全表。

        Returns:
            `DailyRecord` 列表（按源表行序，已剔除人员为空的行）。
        """
        rows = self._sheets.read(self.sheet_id, f"A1:H{self._scan_rows}")
        records: list[DailyRecord] = []
        bad_dates = 0
        for offset, row in enumerate(rows[1:], start=2):
            # 源表姓名也走 `short_name_of`：写「张三（实习）」也能对上群里的「张三」
            person = short_name_of(_cell(row, COL_PERSON))
            if not person:
                continue
            raw_day = _cell(row, COL_DATE)
            record = DailyRecord(
                row_no=offset,
                raw_day=raw_day,
                day=parse_day(raw_day),
                person=person,
                role=_cell(row, COL_ROLE),
                module=_cell(row, COL_MODULE),
                brief=multiline(_cell(row, COL_BRIEF)),
                source=_cell(row, COL_SOURCE),
                handling=multiline(_cell(row, COL_HANDLING)),
                need_weekly=_cell(row, COL_NEED_WEEKLY),
            )
            if record.has_bad_day:
                bad_dates += 1
            records.append(record)
        self._log.info(
            "源表读到 %d 条记录（其中 %d 条日期无法识别）", len(records), bad_dates
        )
        return records
