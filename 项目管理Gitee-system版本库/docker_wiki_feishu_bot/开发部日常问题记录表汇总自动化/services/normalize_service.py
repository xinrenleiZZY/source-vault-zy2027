"""源表规整：`当天问题简述 = 无` 的行，把 `是否需周汇总` 补成「否」。

口径（2026-10-21 定）：

- **只补空白**：仅当 `E=无` 且 `H` 为空时写「否」；
- `H` 已是「是」或其它值 → **不动**，只记 warning（由人工判断）；
- 全表扫，与日期无关；人员为空的行在读取层已剔除；
- `RUN_DRY_RUN=true` → 只落 evidence + 打日志，**一字不写**。

挂载点：`MissingService`（每天 00:00 那次）读完源表后调用；**写表失败不阻断通报**。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from clients import SheetClient
from config import (
    BRIEF_NONE_TEXT,
    COL_NEED_WEEKLY,
    EVIDENCE_DIR,
    WEEKLY_FLAG_NO,
    Settings,
)
from models import DailyRecord

EVIDENCE_PREFIX = "normalize"


def col_letter(index: int) -> str:
    """0 基列号 → 列字母（本用途只需 A~Z）。

    Args:
        index: 0 基列号（0 = A）。

    Returns:
        列字母。
    """
    return chr(ord("A") + index)


def row_segments(rows: Sequence[int]) -> list[tuple[int, int]]:
    """把行号集合合并成连续区间（减少写表请求里的区间数）。

    Args:
        rows: 行号（任意顺序、可重复）。

    Returns:
        `[(起始行, 结束行)]`，按行号升序。
    """
    segments: list[tuple[int, int]] = []
    for row in sorted(set(rows)):
        if segments and row == segments[-1][1] + 1:
            segments[-1] = (segments[-1][0], row)
        else:
            segments.append((row, row))
    return segments


class Normalizer:
    """把「当天无事」的行补上「否」（保守：只补空白）。"""

    def __init__(
        self,
        sheets: SheetClient,
        sheet_id: str,
        settings: Settings,
        logger: logging.Logger,
    ) -> None:
        """初始化。

        Args:
            sheets: 表格客户端。
            sheet_id: 源表页签 ID。
            settings: 运行配置（含 `run_dry_run`）。
            logger: 日志器。
        """
        self._sheets = sheets
        self._sheet_id = sheet_id
        self._settings = settings
        self._log = logger

    def run(self, records: Sequence[DailyRecord]) -> dict[str, Any]:
        """执行规整（幂等，可重复跑）。

        Args:
            records: 已读取的全表记录（本方法**不重新读表**）。

        Returns:
            摘要字典（直接塞进响应 `data["normalize"]`）。
        """
        pending = [record for record in records if _is_blank_need_weekly(record)]
        conflicts = [record for record in records if _is_conflict(record)]
        result: dict[str, Any] = {
            "scanned": len(records),
            "updated": len(pending),
            "dry_run": self._settings.run_dry_run,
            "rows": [_brief(record) for record in pending],
            "conflicts": [_brief(record) for record in conflicts],
        }
        if conflicts:
            self._log.warning(
                "另有 %d 行「简述=无 但 是否需周汇总 已填」，按口径不动：%s",
                len(conflicts),
                "、".join(f"第{r.row_no}行(={r.need_weekly})" for r in conflicts),
            )
        if not pending:
            self._log.info("源表无需规整：简述=无 且 周汇总为空 的行 = 0")
            return result

        ranges = self._ranges(pending)
        path = self._dump(result, ranges)
        if self._settings.run_dry_run:
            self._log.info(
                "[DRY_RUN] 不写源表；将补「否」%d 行，仅留档（%s）：%s",
                len(pending),
                path,
                "、".join(str(record.row_no) for record in pending),
            )
            return result

        self._sheets.write_ranges(ranges)
        self._log.info("源表已规整 %d 行（H 列补「否」），留档 %s", len(pending), path)
        return result

    def _ranges(
        self, pending: Sequence[DailyRecord]
    ) -> list[tuple[str, list[list[Any]]]]:
        """把待改行合并成若干连续区间（每格都写「否」）。"""
        column = col_letter(COL_NEED_WEEKLY)
        ranges: list[tuple[str, list[list[Any]]]] = []
        for start, end in row_segments([record.row_no for record in pending]):
            cells = [[WEEKLY_FLAG_NO] for _ in range(end - start + 1)]
            ranges.append((f"{self._sheet_id}!{column}{start}:{column}{end}", cells))
        return ranges

    def _dump(
        self, result: dict[str, Any], ranges: Sequence[tuple[str, list[list[Any]]]]
    ) -> str:
        """把「将改哪些行 / 写到哪些区间」落 evidence（便于核对与回滚）。"""
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = EVIDENCE_DIR / f"{EVIDENCE_PREFIX}_{stamp}.json"
        path.write_text(
            json.dumps(
                {"result": result, "ranges": [cell_range for cell_range, _ in ranges]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return str(path)


def _is_blank_need_weekly(record: DailyRecord) -> bool:
    """`简述=无` 且 `是否需周汇总` 空白 → 需要补「否」。"""
    return record.brief.strip() == BRIEF_NONE_TEXT and not record.need_weekly.strip()


def _is_conflict(record: DailyRecord) -> bool:
    """`简述=无` 但 `是否需周汇总` 已填了别的值 → 不自动改，只告警。"""
    need = record.need_weekly.strip()
    return (
        record.brief.strip() == BRIEF_NONE_TEXT
        and bool(need)
        and need != WEEKLY_FLAG_NO
    )


def _brief(record: DailyRecord) -> dict[str, Any]:
    """压成便于人看的摘要（响应与日志用）。"""
    return {
        "row_no": record.row_no,
        "person": record.person,
        "day": record.day.isoformat() if record.day else record.raw_day,
        "need_weekly": record.need_weekly,
    }


__all__ = ["Normalizer", "col_letter", "row_segments"]
