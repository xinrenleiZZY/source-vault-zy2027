"""周汇总的「完成 / 失败」通知。

口径与发送策略集中在这里（`summary_service` 只负责调用）：

- **成功、失败都通知**（写入汇总表失败时更要让人知道）；
- `@` 复用 `RUN_REPORTERS`（`RosterService.require_reporters`），发到 `FEISHU_CHAT_ID` 指向的群；
- 拿不到接收人 open_id（比如人不在群里）→ **降级为不带 @ 照发**，只记 warning；
- 消息发送失败 → 再试一次（`config.NOTIFY_ATTEMPTS`）；仍失败**只记 warning，不改任务成败**。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from config import (
    MESSAGE_AT_TOKEN,
    MSG_SUBJECT,
    MSG_WEEKLY_DONE,
    MSG_WEEKLY_FAILED,
    NOTIFY_ATTEMPTS,
)
from exceptions import MessageSendError, RosterError
from models import PeriodKey, RoleSummary, Roster

from .cards import STYLE_WEEKLY_DONE, STYLE_WEEKLY_FAILED, CardStyle
from .notify import Notifier
from .roster_service import RosterService


def render_done(period: PeriodKey, summaries: Sequence[RoleSummary], total: int) -> str:
    """拼出「汇总完成」文案。

    Args:
        period: 周期。
        summaries: 各人员类型的汇总（只报合计，不含明细）。
        total: 命中记录数。

    Returns:
        含 `{at}` 占位符的完整文案。
    """
    breakdown = "、".join(f"{item.role} {item.total}" for item in summaries if item.total)
    return MSG_WEEKLY_DONE.format(
        subject=MSG_SUBJECT,
        period=period.text(),
        total=total,
        breakdown=breakdown or "无",
        at=MESSAGE_AT_TOKEN,
    )


def render_failed(period: PeriodKey, reason: str) -> str:
    """拼出「汇总失败」文案。

    Args:
        period: 周期。
        reason: 失败原因（含行号 + 人 + 值，便于直接去改）。

    Returns:
        含 `{at}` 占位符的完整文案。
    """
    return MSG_WEEKLY_FAILED.format(
        subject=MSG_SUBJECT, period=period.text(), reason=reason, at=MESSAGE_AT_TOKEN
    )


class WeeklyNotifier:
    """周汇总通知出口（负责 @ 接收人、重试与降级）。"""

    def __init__(
        self,
        notifier: Notifier,
        roster: Roster,
        roster_service: RosterService,
        logger: logging.Logger,
    ) -> None:
        self._notifier = notifier
        self._roster = roster
        self._roster_service = roster_service
        self._log = logger

    def done(self, period: PeriodKey, summaries: Sequence[RoleSummary], total: int) -> tuple[list[str], bool]:
        """发「汇总完成」通知。

        Args:
            period: 周期。
            summaries: 各人员类型的汇总。
            total: 命中记录数。

        Returns:
            `(warnings, 是否真的发出去了)`。
        """
        text = render_done(period, summaries, total)
        return self._send(text, period, STYLE_WEEKLY_DONE)

    def failed(self, period: PeriodKey, reason: str) -> None:
        """发「汇总失败」通知（失败也不上抛）。

        Args:
            period: 周期。
            reason: 失败原因。
        """
        self._send(render_failed(period, reason), period, STYLE_WEEKLY_FAILED)

    def _send(self, text: str, period: PeriodKey, style: CardStyle) -> tuple[list[str], bool]:
        """发送：解析 @ 人 → 发送（失败再试）→ 仍失败只记 warning。

        Args:
            text: 含 `{at}` 占位符的文案。
            period: 周期（作卡片标题副标题）。
            style: 卡片外观（成功绿 / 失败红）。

        Returns:
            `(warnings, 是否真的发出去了)`。
        """
        warnings: list[str] = []
        try:
            open_ids = self._roster_service.require_reporters(self._roster)
        except RosterError as exc:
            self._log.warning("拿不到通报接收人的 open_id，改为不带 @ 发送：%s", exc)
            open_ids = []
            warnings.append(f"未 @ 到通报接收人：{exc}")

        attempts = max(1, NOTIFY_ATTEMPTS)
        last_error = ""
        for attempt in range(1, attempts + 1):
            try:
                sent = self._notifier.send(
                    text, open_ids, subtitle=period.text(), style=style
                )
                self._log.info("周汇总通知已%s：%s", "发出" if sent else "留档（DRY_RUN）", text)
                return warnings, sent
            except MessageSendError as exc:
                last_error = str(exc)
                self._log.error(
                    "周汇总通知发送失败（第 %d/%d 次）：%s", attempt, attempts, exc, exc_info=True
                )
        warnings.append(f"汇总通知发送失败：{last_error}")
        return warnings, False


__all__ = ["WeeklyNotifier", "render_done", "render_failed"]
