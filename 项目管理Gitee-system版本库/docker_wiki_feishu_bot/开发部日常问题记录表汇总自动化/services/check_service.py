"""17:30 填写检查（周一~周六）。

一条消息里**逐行 @ 对应人员**（比给每人单独发一条更安静），文案见设计方案 §3.1。
"""

from __future__ import annotations

import logging
from datetime import date

from config import (
    DETAIL_SEPARATOR,
    MSG_CHECK_BAD_DATE,
    MSG_CHECK_INCOMPLETE,
    MSG_CHECK_NOT_RECORDED,
    MSG_CHECK_TAIL,
    Settings,
    is_workday,
)
from models import BaseResponse, FillIssue, IssueKind, Roster, SkipReason, TaskName

from .aggregate import last_record_by_person
from .cards import check_subtitle
from .check_rules import find_issue
from .notify import Notifier
from .records import RecordService


def render_issue(issue: FillIssue, example: str) -> str:
    """把问题渲染成**短句**（卡片里逐行 `@某人 短句`，表名与催促不重复）。

    Args:
        issue: 填写问题。
        example: 日期示例（当天 ISO），用于"日期无法识别"文案。

    Returns:
        该行的正文（不含 `@`）。
    """
    if issue.kind is IssueKind.BAD_DATE:
        return MSG_CHECK_BAD_DATE.format(raw=issue.raw_day, example=example)
    if issue.kind is IssueKind.INCOMPLETE:
        return MSG_CHECK_INCOMPLETE.format(fields=DETAIL_SEPARATOR.join(issue.missing))
    return MSG_CHECK_NOT_RECORDED


def render_tail(issues: list[FillIssue]) -> str:
    """共性尾巴：有人属于「还需去填」类（未填写 / 未填完整）时才出现。

    日期错误的人自带指令（「请改为 …格式」），所以**只有**日期错误时不加尾巴，避免误导。

    Args:
        issues: 逐人问题。

    Returns:
        尾巴文案；不需要时为空串。
    """
    need_fill = any(issue.kind is not IssueKind.BAD_DATE for issue in issues)
    return MSG_CHECK_TAIL if need_fill else ""


class CheckService:
    """17:30 检查服务。"""

    def __init__(
        self,
        records: RecordService,
        roster: Roster,
        notifier: Notifier,
        settings: Settings,
        logger: logging.Logger,
    ) -> None:
        self._records = records
        self._roster = roster
        self._notifier = notifier
        self._settings = settings
        self._log = logger

    def run(self, today: date) -> BaseResponse:
        """执行检查并提醒。

        Args:
            today: 目标日（当天）。

        Returns:
            结构化响应（`data.issues` 为逐人问题）。
        """
        target = today.isoformat()
        if not is_workday(today):
            self._log.info("今天不是填写日，跳过检查")
            return BaseResponse.skipped(TaskName.CHECK, SkipReason.REST_DAY, target_date=target)

        records = self._records.load()
        # 用源表人名当锚校正短名：昵称写成「姓名-部门」或「部门-姓名」都能对上
        roster = self._roster.resolve(record.person for record in records)
        latest = last_record_by_person(records)
        issues: list[FillIssue] = []
        for member in roster.fillers:
            name = member.short_name
            day_records = [
                record for record in records if record.person == name and record.day == today
            ]
            issue = find_issue(name, day_records, latest.get(name))
            if issue is not None:
                issues.append(issue.model_copy(update={"member": member}))

        warnings = self._name_warnings(records, roster)
        if not issues:
            self._log.info("全部填写正常，无需提醒")
            return BaseResponse.ok(
                TaskName.CHECK, target_date=target, data={"issues": []}, warnings=warnings
            )

        blocks = [
            (issue.member.open_id if issue.member else "", render_issue(issue, target))
            for issue in issues
        ]
        sent = self._notifier.send_blocks(
            blocks,
            tail=render_tail(issues),
            subtitle=check_subtitle(len(issues), today),
        )
        self._log.info("已提醒 %d 人：%s", len(issues), "、".join(issue.name for issue in issues))
        return BaseResponse.ok(
            TaskName.CHECK,
            target_date=target,
            data={"issues": [issue.model_dump(mode="json") for issue in issues]},
            message_sent=sent,
            warnings=warnings,
        )

    def _name_warnings(self, records: list, roster: Roster) -> list[str]:
        """给出「名单对不上」的告警（不阻断，见设计方案 §3.5）。

        Args:
            records: 全部源表记录。
            roster: 已用源表人名校正过的名单。

        Returns:
            告警文本列表。
        """
        source_names = {record.person for record in records}
        source_only = roster.missing_in_group(source_names)
        group_only = [
            member.short_name for member in roster.fillers if member.short_name not in source_names
        ]
        suspects = [
            name for name in group_only if source_only or not roster.is_first_seen(name)
        ]
        warnings: list[str] = []
        if source_only:
            warnings.append(
                "源表出现但群里没有（可能已离职/改了昵称）："
                + DETAIL_SEPARATOR.join(source_only)
            )
        if suspects:
            warnings.append(
                "疑似改名或从未填过："
                + DETAIL_SEPARATOR.join(suspects)
                + "；确认可在 config.NAME_ALIASES 加映射 {\"新名\": \"旧名\"}"
            )
        return warnings
