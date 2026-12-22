"""周汇总通知：文案逐字 + 发送策略（脱网）。"""

from __future__ import annotations

import datetime as dt
import logging

from exceptions import MessageSendError, RosterError
from models import PeriodKey, RoleSummary
from services.weekly_notify import WeeklyNotifier, render_done, render_failed

PERIOD = PeriodKey(
    year=2026, month=10, week_no=1, start=dt.date(2026, 10, 5), end=dt.date(2026, 10, 11)
)


def summary(role: str, counts: dict[str, int]) -> RoleSummary:
    """造一个人员类型汇总。"""
    return RoleSummary(period=PERIOD, role=role, counts=counts)


class FakeNotifier:
    """只记录调用；可按次数模拟发送失败。"""

    def __init__(self, *, fail_times: int = 0, sent: bool = True) -> None:
        self.calls: list[dict] = []
        self._fail_times = fail_times
        self._sent = sent

    def send(self, text, at_open_ids=(), at_all=False, subtitle="", style=None):
        """记录一次调用（新参数只用于卡片，替身收下即可）。"""
        self.calls.append({"text": text, "at": list(at_open_ids), "at_all": at_all})
        if len(self.calls) <= self._fail_times:
            raise MessageSendError("模拟发送失败")
        return self._sent


class FakeRosterService:
    """按需返回接收人 open_id，或抛错。"""

    def __init__(self, *, open_ids: tuple[str, ...] = ("ou_sun",), error: Exception | None = None):
        self._open_ids = open_ids
        self._error = error

    def require_reporters(self, roster: object) -> list[str]:  # noqa: ARG002
        """返回接收人 open_id。"""
        if self._error is not None:
            raise self._error
        return list(self._open_ids)


def build(
    *,
    fail_times: int = 0,
    sent: bool = True,
    roster_error: Exception | None = None,
) -> tuple[WeeklyNotifier, FakeNotifier]:
    """组一个 WeeklyNotifier（带替身）。"""
    notifier = FakeNotifier(fail_times=fail_times, sent=sent)
    weekly = WeeklyNotifier(
        notifier,
        None,  # type: ignore[arg-type]
        FakeRosterService(error=roster_error),  # type: ignore[arg-type]
        logging.getLogger("test"),
    )
    return weekly, notifier


# ────────────────────────── 文案逐字 ──────────────────────────
def test_render_done_reports_counts_only() -> None:
    summaries = [summary("开发", {"采购/下单": 4}), summary("设计", {}), summary("转正助理", {"其他": 2})]
    assert render_done(PERIOD, summaries, 6) == (
        "开发部日常问题记录表 第一周（5-11）汇总完成：共 6 条记录（开发 4、转正助理 2）{at}。"
    )


def test_render_done_without_any_count() -> None:
    assert "（无）" in render_done(PERIOD, [summary("开发", {})], 0)


def test_render_failed_keeps_reason() -> None:
    assert render_failed(PERIOD, "第 210 行 许雪玲 → '检查ai'") == (
        "开发部日常问题记录表 第一周（5-11）汇总失败：第 210 行 许雪玲 → '检查ai'{at}。"
    )


# ────────────────────────── 发送策略 ──────────────────────────
def test_done_sends_with_reporter() -> None:
    weekly, notifier = build()
    warnings, sent = weekly.done(PERIOD, [summary("开发", {"其他": 1})], 1)
    assert (warnings, sent) == ([], True)
    assert notifier.calls[0]["at"] == ["ou_sun"]
    assert notifier.calls[0]["at_all"] is False
    assert "{at}" in notifier.calls[0]["text"]  # @ 由消息层原位替换


def test_missing_reporter_degrades_and_still_sends() -> None:
    """拿不到接收人 open_id → 不带 @ 照发，只记 warning。"""
    weekly, notifier = build(roster_error=RosterError("孙玥 不在群里"))
    warnings, sent = weekly.done(PERIOD, [summary("开发", {"其他": 1})], 1)

    assert sent is True
    assert notifier.calls[0]["at"] == []
    assert "未 @ 到通报接收人" in warnings[0]


def test_send_failure_is_retried_once_then_succeeds() -> None:
    weekly, notifier = build(fail_times=1)
    warnings, sent = weekly.done(PERIOD, [summary("开发", {"其他": 1})], 1)

    assert len(notifier.calls) == 2  # 首次 + 重试 1 次
    assert (warnings, sent) == ([], True)


def test_send_failure_finally_warns_but_does_not_raise() -> None:
    weekly, notifier = build(fail_times=99)
    warnings, sent = weekly.done(PERIOD, [summary("开发", {"其他": 1})], 1)

    assert len(notifier.calls) == 2
    assert sent is False
    assert "汇总通知发送失败" in warnings[0]


def test_failed_notification_never_raises() -> None:
    weekly, notifier = build(fail_times=99)
    weekly.failed(PERIOD, "读表失败")  # 不应抛异常
    assert len(notifier.calls) == 2


def test_dry_run_is_not_a_failure() -> None:
    """DRY_RUN 下 `send` 返回 False，但那是"留档"而非失败。"""
    weekly, _ = build(sent=False)
    warnings, sent = weekly.done(PERIOD, [summary("开发", {"其他": 1})], 1)
    assert (warnings, sent) == ([], False)
