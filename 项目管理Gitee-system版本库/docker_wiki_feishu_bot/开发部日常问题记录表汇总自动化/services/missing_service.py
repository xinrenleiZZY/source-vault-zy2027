"""00:00 未填通报（给通报接收人，通常是孙玥）。

口径（设计方案 §2.2）：
- 目标日 = **触发日 − 1 天**（计划任务里的"24:00"其实跑在次日 00:00）；
- 取**终态**；
- **只 @ 通报接收人**，不再重复打扰当事人；
- 目标日是休息日 → 静默跳过；
- 读完源表后**顺带规整**（`简述=无` 的 H 列补「否」，见 `normalize_service`），**写表失败不阻断通报**。
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from config import (
    DETAIL_SEPARATOR,
    MESSAGE_AT_TOKEN,
    MSG_MISSING,
    MSG_MISSING_DETAILED,
    MSG_MISSING_INCOMPLETE_ONLY,
    MSG_SUBJECT,
    Settings,
    is_workday,
)
from exceptions import SheetWriteError
from models import (
    BaseResponse,
    DailyRecord,
    FillIssue,
    IssueKind,
    Roster,
    SkipReason,
    TaskName,
)

from .aggregate import last_record_by_person
from .check_rules import find_issue
from .normalize_service import Normalizer
from .notify import Notifier
from .records import RecordService
from .roster_service import RosterService


def render_text(issues: list[FillIssue]) -> str:
    """拼出通报文案。

    Args:
        issues: 有问题的逐人条目。

    Returns:
        含 `{at}` 占位符的完整文案。
    """
    not_recorded = [issue.name for issue in issues if issue.kind is IssueKind.NOT_RECORDED]
    details = [
        issue.bracket_text() for issue in issues if issue.kind is not IssueKind.NOT_RECORDED
    ]
    names = DETAIL_SEPARATOR.join(not_recorded)
    joined_details = DETAIL_SEPARATOR.join(details)
    if not_recorded and details:
        return MSG_MISSING_DETAILED.format(
            subject=MSG_SUBJECT, names=names, details=joined_details, at=MESSAGE_AT_TOKEN
        )
    if not_recorded:
        return MSG_MISSING.format(subject=MSG_SUBJECT, names=names, at=MESSAGE_AT_TOKEN)
    return MSG_MISSING_INCOMPLETE_ONLY.format(
        subject=MSG_SUBJECT,
        names=DETAIL_SEPARATOR.join(issue.name for issue in issues),
        details=joined_details,
        at=MESSAGE_AT_TOKEN,
    )


class MissingService:
    """00:00 通报服务。"""

    def __init__(
        self,
        records: RecordService,
        roster: Roster,
        roster_service: RosterService,
        notifier: Notifier,
        normalizer: Normalizer,
        settings: Settings,
        logger: logging.Logger,
    ) -> None:
        self._records = records
        self._roster = roster
        self._roster_service = roster_service
        self._notifier = notifier
        self._normalizer = normalizer
        self._settings = settings
        self._log = logger

    def run(self, today: date) -> BaseResponse:
        """执行通报。

        Args:
            today: 触发日（实际跑在 00:00，目标日要减一天）。

        Returns:
            结构化响应。
        """
        target_day = today - timedelta(days=1)
        target = target_day.isoformat()
        if not is_workday(target_day):
            self._log.info("目标日 %s 是休息日，跳过未填通报", target)
            return BaseResponse.skipped(TaskName.MISSING, SkipReason.REST_DAY, target_date=target)

        records = self._records.load()
        # 用源表人名当锚校正短名：昵称写成「姓名-部门」或「部门-姓名」都能对上
        roster = self._roster.resolve(record.person for record in records)
        warnings: list[str] = []
        normalize = self._normalize(records, warnings)
        latest = last_record_by_person(records)
        issues: list[FillIssue] = []
        for member in roster.fillers:
            name = member.short_name
            day_records = [
                record for record in records if record.person == name and record.day == target_day
            ]
            issue = find_issue(name, day_records, latest.get(name))
            if issue is not None:
                issues.append(issue.model_copy(update={"member": member}))

        if not issues:
            self._log.info("目标日 %s 全员填写正常，无需通报", target)
            return BaseResponse.ok(
                TaskName.MISSING,
                target_date=target,
                data={"issues": [], "normalize": normalize},
                warnings=warnings,
            )

        text = render_text(issues)
        open_ids = self._roster_service.require_reporters(roster)
        sent = self._notifier.send(text, open_ids, subtitle=f"{target_day:%m-%d}")
        return BaseResponse.ok(
            TaskName.MISSING,
            target_date=target,
            data={
                "issues": [issue.model_dump(mode="json") for issue in issues],
                "normalize": normalize,
            },
            message_sent=sent,
            warnings=warnings,
        )

    def _normalize(
        self, records: list[DailyRecord], warnings: list[str]
    ) -> dict[str, Any]:
        """顺带规整源表（`简述=无` → `H=否`）。

        写表失败 **只记 warning，不阻断通报** —— 通报是核心职责。

        Args:
            records: 已读取的全表记录。
            warnings: 响应/日志用的告警列表（就地追加）。

        Returns:
            规整摘要；失败时 ``{"failed": True, "reason": ...}``。
        """
        try:
            return self._normalizer.run(records)
        except SheetWriteError as exc:
            self._log.error("源表规整失败（不影响通报）：%s", exc, exc_info=True)
            warnings.append(f"源表规整失败：{exc}")
            return {"failed": True, "reason": str(exc)}
