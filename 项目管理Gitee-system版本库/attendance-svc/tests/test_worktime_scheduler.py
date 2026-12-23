from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from hr_attendance_service.worktime_scheduler import (
    DAILY_TASK,
    MONTHLY_TASK,
    due_tasks,
    schedule_key,
    scheduler_catalog,
    task_period,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")


def test_worktime_scheduler_due_times_and_periods():
    assert due_tasks(datetime(2026, 12, 19, 9, 29, tzinfo=SHANGHAI)) == []
    daily = due_tasks(datetime(2026, 12, 19, 9, 30, tzinfo=SHANGHAI))
    assert [item[0] for item in daily] == [DAILY_TASK]
    assert daily[0][2:] == (date(2026, 12, 1), date(2026, 12, 31))

    first_day = due_tasks(datetime(2027, 1, 1, 9, 30, tzinfo=SHANGHAI))
    assert [item[0] for item in first_day] == [DAILY_TASK, MONTHLY_TASK]
    assert first_day[1][2:] == (date(2026, 12, 1), date(2026, 12, 31))
    assert task_period(MONTHLY_TASK, date(2027, 1, 1)) == (
        date(2026, 12, 1),
        date(2026, 12, 31),
    )


def test_scheduler_keys_and_catalog_are_stable():
    scheduled = datetime(2026, 12, 19, 9, 30, tzinfo=SHANGHAI)
    assert schedule_key(DAILY_TASK, scheduled) == "DAILY_CURRENT_MONTH:20261219"
    catalog = scheduler_catalog(scheduled)
    assert [item["task_type"] for item in catalog] == [DAILY_TASK, MONTHLY_TASK]
    assert [item["schedule"] for item in catalog] == [
        "每天 09:30",
        "每月 1 日 09:30",
    ]
