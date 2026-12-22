"""周一 08:00 周汇总（读 → 算 → 写 → 通知，幂等）。

- 只取**上一个完整周（周一~周日）**且 `H 列 = 是` 的记录；
- 列位置**按线上表头文本定位**（`人员类型` 与 `合计` 之间都是模块列）；
- 命中已有周期行 → 覆盖；未命中 → 在最后一行之后追加连续 4 行；
- 同一周重复执行结果一致；
- **成功/失败都会通知通报接收人**（见 `weekly_notify.py`）；
- 失败分两种：`FeishuError`（接口瞬时故障）会重试，`DataError`（数据脏）不重试。
"""

from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime
from typing import Any

from clients import SheetClient
from config import (
    EVIDENCE_DIR,
    ROLE_ORDER,
    SUMMARY_SCAN_COLS,
    WEEKLY_RETRY_ATTEMPTS,
    WEEKLY_RETRY_WAIT,
    Settings,
)
from exceptions import (
    DailyIssueError,
    DataError,
    FeishuError,
    SummaryLocateError,
    SummaryStructureError,
)
from models import (
    BaseResponse,
    ColumnPlan,
    PeriodKey,
    RoleSummary,
    SkipReason,
    SummaryPlan,
    TaskName,
)
from utils import text_of, to_int

from .aggregate import build_details, count_by_role, validate_for_summary
from .columns import build_column_plan
from .period import last_week_range, period_of, week_no_from_text
from .records import RecordService
from .weekly_notify import WeeklyNotifier


class SummaryService:
    """周汇总服务（含失败通知与瞬时故障重试）。"""

    def __init__(
        self,
        sheets: SheetClient,
        records: RecordService,
        settings: Settings,
        logger: logging.Logger,
        weekly_notifier: WeeklyNotifier,
    ) -> None:
        self._sheets = sheets
        self._records = records
        self._settings = settings
        self._log = logger
        self._notify = weekly_notifier
        self.sheet_id = settings.feishu_sheet_id_summary

    def run(self, today: date) -> BaseResponse:
        """执行周汇总。

        Args:
            today: 触发日（应为周一）。

        Returns:
            结构化响应。

        Raises:
            DailyIssueError: 汇总失败时**原样上抛**（退出码语义不变），但会先给接收人发一条失败通知。
        """
        target = today.isoformat()
        if today.weekday() != 0:
            return BaseResponse.skipped(
                TaskName.WEEKLY, SkipReason.NOT_MONDAY, target_date=target
            )
        start, end = last_week_range(today)
        return self._with_retry(target, start, end, period_of(start))

    def _with_retry(
        self, target: str, start: date, end: date, period: PeriodKey
    ) -> BaseResponse:
        """驱动一次汇总：`FeishuError` 值得重试，`DataError` 不值得。

        Args:
            target: 目标日（ISO）。
            start: 取值窗口起始日（周一）。
            end: 取值窗口结束日（周日）。
            period: 周期。

        Returns:
            结构化响应。

        Raises:
            DailyIssueError: 重试仍失败时上抛（会先发失败通知）。
        """
        attempts = max(1, WEEKLY_RETRY_ATTEMPTS)
        last: FeishuError | None = None
        for attempt in range(1, attempts + 1):
            try:
                return self._summarize(target, start, end, period)
            except DataError as exc:
                # 数据脏：重试必然同样失败，直接报出来（异常文案里已带行号+人+值）
                self._log.error("汇总因数据问题中断，重试无意义：%s", exc, exc_info=True)
                self._notify.failed(period, str(exc))
                raise
            except FeishuError as exc:
                last = exc
                if attempt < attempts:
                    self._log.warning(
                        "第 %d/%d 次尝试遇接口错误，%.0fs 后重试：%s",
                        attempt,
                        attempts,
                        WEEKLY_RETRY_WAIT,
                        exc,
                    )
                    time.sleep(WEEKLY_RETRY_WAIT)
                    continue
            except DailyIssueError as exc:
                self._log.error("汇总失败：%s", exc, exc_info=True)
                self._notify.failed(period, str(exc))
                raise
        assert last is not None
        self._log.error("接口错误重试 %d 次仍失败：%s", attempts, last, exc_info=last)
        self._notify.failed(period, str(last))
        raise last

    def _summarize(
        self, target: str, start: date, end: date, period: PeriodKey
    ) -> BaseResponse:
        """读 → 算 → 写 → 通知完成。

        Args:
            target: 目标日（ISO）。
            start: 取值窗口起始日（周一）。
            end: 取值窗口结束日（周日）。
            period: 周期。

        Returns:
            结构化响应（未命中任何记录时返回 `skipped`，不发通知）。
        """
        records = self._records.load()
        selected = [
            record
            for record in records
            if record.needs_weekly and record.day is not None and start <= record.day <= end
        ]
        self._log.info(
            "统计区间 %s ~ %s（%s）：命中 %d 条（H=是）", start, end, period.text(), len(selected)
        )
        if not selected:
            return BaseResponse.skipped(TaskName.WEEKLY, SkipReason.NO_DATA, target_date=target)

        header_rows = self._sheets.read(self.sheet_id, "A1:AZ1")
        if not header_rows:
            raise SummaryStructureError("汇总表为空，读不到表头")
        columns = build_column_plan(header_rows[0])
        validate_for_summary(selected, columns.module_cols, ROLE_ORDER)

        counts = count_by_role(selected, columns.module_cols)
        summaries = [
            RoleSummary(
                period=period,
                role=role,
                counts=counts.get(role, {}),
                details=build_details([r for r in selected if r.role == role]),
            )
            for role in ROLE_ORDER
        ]
        mapping, last_row = self._locate(columns)
        rows_hit = [
            mapping[key]
            for key in ((*period.match_key, role) for role in ROLE_ORDER)
            if key in mapping
        ]
        overwriting = len(rows_hit) == len(ROLE_ORDER)
        start_row = min(rows_hit) if overwriting else last_row + 1
        plan = SummaryPlan(
            sheet_id=self.sheet_id,
            start_row=start_row,
            summaries=summaries,
            overwriting=overwriting,
        )
        cell_range = plan.a1_range(columns)
        values = plan.values(columns)
        self._dump_plan(cell_range, values, overwriting)
        self._log.info(
            "%s %s（%d 行）", "覆盖已有行" if overwriting else "追加新行", cell_range, len(values)
        )

        dry_run = self._settings.run_dry_run
        if dry_run:
            self._log.info("[DRY_RUN] 不写表")
        else:
            self._sheets.write(cell_range, values)

        warnings, notified = self._notify.done(period, summaries, len(selected))
        data: dict[str, Any] = {
            "range": cell_range,
            "period": period.text(),
            "overwriting": overwriting,
            "rows": len(values),
            "dry_run": dry_run,
            "notified": notified,
        }
        if dry_run:
            data["values"] = values  # 排练时把写表内容一并返回，便于核对
        return BaseResponse.ok(
            TaskName.WEEKLY,
            target_date=target,
            message_sent=notified,
            warnings=warnings,
            data=data,
        )

    def _locate(self, columns: ColumnPlan) -> tuple[dict[tuple, int], int]:
        """定位已有的 `(年, 月, 周序号, 人员类型)` 行。

        Args:
            columns: 列契约。

        Returns:
            `(映射, 最后一个非空行号)`。
        """
        rows = self._sheets.read(
            self.sheet_id, f"A1:{SUMMARY_SCAN_COLS}{self._settings.summary_scan_rows}"
        )
        col_year, col_month, col_period, col_role = columns.prefix_cols
        mapping: dict[tuple, int] = {}
        last_row = 1
        for offset, row in enumerate(rows[1:], start=2):
            role = text_of(row[col_role]) if col_role < len(row) else ""
            if not role:
                continue
            last_row = offset
            year = to_int(row[col_year] if col_year < len(row) else None)
            month = to_int(row[col_month] if col_month < len(row) else None)
            week_no = week_no_from_text(text_of(row[col_period] if col_period < len(row) else ""))
            if year is None or month is None or week_no is None:
                self._log.warning("第 %d 行定位键不完整，跳过：%s", offset, row[:4])
                continue
            mapping[(year, month, week_no, role)] = offset
        if last_row == 1 and not mapping:
            raise SummaryLocateError("汇总表里没有任何数据行，且第 2 行也定位不到")
        return mapping, last_row

    def _dump_plan(self, cell_range: str, values: list[list[Any]], overwriting: bool) -> None:
        """把写表计划落 evidence（便于回滚核对）。

        Args:
            cell_range: 目标区间。
            values: 待写入的值。
            overwriting: 是否覆盖。
        """
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = EVIDENCE_DIR / f"write_{stamp}.json"
        path.write_text(
            json.dumps(
                {"range": cell_range, "overwriting": overwriting, "values": values},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self._log.info("写表计划已留档：%s", path)


__all__ = ["SummaryService", "build_column_plan"]
