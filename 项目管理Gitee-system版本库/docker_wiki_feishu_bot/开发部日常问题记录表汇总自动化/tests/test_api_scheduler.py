"""scheduler / cron 测试（脱网，不触发任何真实任务）。

重点钉住一个**会致命的坑**：APScheduler 的数字周字段按 `0=周一` 解释，
而标准 cron 是 `0=周日、1=周一`。`0 8 * * 1` 若直接交给 `from_crontab`，
会算成**周二** —— 周汇总会因"非周一"被 core 静默跳过，永远不执行。
"""

from __future__ import annotations

import datetime as dt
import json

import pytest
from api import paths
from api.contracts import SchedulePatch
from api.cron import cron_trigger, normalize_cron, validate_cron
from api.scheduler import DEFAULT_CRONS, TaskScheduler
from api.service import TaskService

FRIDAY = dt.datetime(2026, 10, 16, 15, 57)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("0 8 * * 1", "0 8 * * mon"),
        ("0 17 * * 1-6", "0 17 * * mon-sat"),
        ("0 0 * * *", "0 0 * * *"),
        ("0 9 * * 0", "0 9 * * sun"),
        ("0 9 * * 7", "0 9 * * sun"),
        ("0 9 * * 1,3,5", "0 9 * * mon,wed,fri"),
        ("0 9 * * */2", "0 9 * * */2"),
        ("0 9 * * mon-fri", "0 9 * * mon-fri"),
        ("0 9 * * SUN", "0 9 * * sun"),
        ("0 9 * * 1-5/2", "0 9 * * mon-fri/2"),
    ],
)
def test_normalize_cron(expr: str, expected: str) -> None:
    assert normalize_cron(expr) == expected


@pytest.mark.parametrize(
    "expr",
    ["", "bad", "0 8 * *", "0 8 * * 9", "0 8 * * mon-", "0 8 * * -1", "0 8 * * 1,,2",
     "0 8 * * mon/", "0 25 * * 1", "60 8 * * 1", "0 8 32 * 1", "0 8 0 * 1", "0 8 * 13 1"],
)
def test_validate_cron_rejects_bad(expr: str) -> None:
    with pytest.raises(ValueError):
        validate_cron(expr)


def test_validate_cron_returns_original_text() -> None:
    assert validate_cron("  0 17 * * 1-6  ") == "0 17 * * 1-6"


def test_weekly_cron_lands_on_monday() -> None:
    """回归：`0 8 * * 1` 必须落在**周一**（2026-10-19），不是周二。"""
    nxt = cron_trigger("0 8 * * 1").get_next_fire_time(None, FRIDAY)
    assert nxt.date() == dt.date(2026, 10, 19)
    assert nxt.weekday() == 0
    assert (nxt.hour, nxt.minute) == (8, 0)


def test_remind_cron_covers_monday_and_not_sunday() -> None:
    """回归：`1-6` 必须含周一、不含周日。"""
    trigger = cron_trigger("0 17 * * 1-6")
    after_sunday = trigger.get_next_fire_time(None, dt.datetime(2026, 10, 18, 0, 0))
    assert after_sunday.weekday() == 0
    assert after_sunday.date() == dt.date(2026, 10, 19)
    after_saturday = trigger.get_next_fire_time(None, dt.datetime(2026, 10, 17, 23, 59))
    assert after_saturday.weekday() == 0


def test_default_crons_are_valid() -> None:
    assert set(DEFAULT_CRONS) == {"remind", "check", "missing", "weekly"}
    for expr in DEFAULT_CRONS.values():
        validate_cron(expr)


# ────────────────────────── TaskScheduler ──────────────────────────
def test_update_unknown_task_raises() -> None:
    with pytest.raises(KeyError):
        TaskScheduler(TaskService()).update("bogus", SchedulePatch(enabled=False))


def test_update_bad_cron_raises() -> None:
    with pytest.raises(ValueError):
        TaskScheduler(TaskService()).update("check", SchedulePatch(cron="bad"))


def test_start_pause_resume_and_persist() -> None:
    scheduler = TaskScheduler(TaskService())
    scheduler.start()
    try:
        items = {item.task: item for item in scheduler.list_schedules()}
        assert items["check"].enabled is True
        assert items["check"].next_run  # 已启动 → 有下次触发时间
        assert "T08:00:00" in items["weekly"].next_run

        paused = scheduler.set_enabled("check", False)
        assert paused.enabled is False
        assert paused.next_run == ""
    finally:
        scheduler.shutdown()

    saved = json.loads(paths.schedules_file().read_text(encoding="utf-8"))
    assert saved["check"] == {"enabled": False, "cron": DEFAULT_CRONS["check"]}

    fresh = TaskScheduler(TaskService())
    fresh.start()
    try:
        assert {i.task: i.enabled for i in fresh.list_schedules()}["check"] is False
    finally:
        fresh.shutdown()


def test_update_cron_is_persisted() -> None:
    scheduler = TaskScheduler(TaskService())
    scheduler.start()
    try:
        item = scheduler.update("weekly", SchedulePatch(cron="0 9 * * 2"))
        assert item.cron == "0 9 * * 2"
    finally:
        scheduler.shutdown()
    saved = json.loads(paths.schedules_file().read_text(encoding="utf-8"))
    assert saved["weekly"]["cron"] == "0 9 * * 2"


def test_corrupt_schedule_file_falls_back_to_defaults() -> None:
    path = paths.schedules_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ 坏掉", encoding="utf-8")
    scheduler = TaskScheduler(TaskService())
    scheduler.start()
    try:
        assert {item.task: item.cron for item in scheduler.list_schedules()} == DEFAULT_CRONS
    finally:
        scheduler.shutdown()


def test_scheduler_disabled_by_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KFW_SCHEDULER_ENABLED", "false")
    scheduler = TaskScheduler(TaskService())
    scheduler.start()
    assert scheduler.list_schedules()[0].next_run == ""
    scheduler.shutdown()


def test_shutdown_then_start_again_is_safe() -> None:
    """回归：APScheduler 实例 shutdown 后不可复用，重复 start/shutdown 不能炸。"""
    scheduler = TaskScheduler(TaskService())
    scheduler.start()
    scheduler.shutdown()
    scheduler.start()
    try:
        assert scheduler.list_schedules()[0].next_run
    finally:
        scheduler.shutdown()
