"""17:00 提醒填写（周一~周六）。"""

from __future__ import annotations

import logging
from datetime import date

from config import MSG_REMIND, REMIND_AT_ALL, Settings, is_workday
from models import BaseResponse, SkipReason, TaskName

from .notify import Notifier


class RemindService:
    """发一条全员提醒。"""

    def __init__(self, notifier: Notifier, settings: Settings, logger: logging.Logger) -> None:
        self._notifier = notifier
        self._settings = settings
        self._log = logger

    def run(self, today: date) -> BaseResponse:
        """执行提醒。

        Args:
            today: 目标日（当天）。

        Returns:
            结构化响应。
        """
        target = today.isoformat()
        if not is_workday(today):
            self._log.info("今天不是填写日，跳过提醒")
            return BaseResponse.skipped(TaskName.REMIND, SkipReason.REST_DAY, target_date=target)
        sent = self._notifier.send(MSG_REMIND, at_all=REMIND_AT_ALL)
        return BaseResponse.ok(
            TaskName.REMIND,
            target_date=target,
            data={"text": MSG_REMIND, "at_all": REMIND_AT_ALL},
            message_sent=sent,
        )
