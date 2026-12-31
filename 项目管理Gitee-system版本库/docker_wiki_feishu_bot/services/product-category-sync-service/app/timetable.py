"""定时表（周一至周六，用户 2026-12-22 定）。

- `run_once`：9:00–20:30 每半小时跑一轮新品分类（21:00 不跑）。
- `remind`：16:00 审核提醒（审核状态为空、其余列填完的行 @ 审核人 + 私聊他一份）。
- `check_names`：8:00–21:00 每小时一轮新品分配表品名检查（每天，不限周几）。
- `name_summary`：17:40 当天品名问题汇总私聊。

纯常量、不依赖 APScheduler，单测可以直接断言。
"""

from __future__ import annotations

__all__ = ["CRON_JOBS", "TIMEZONE"]

TIMEZONE = "Asia/Shanghai"
CRON_JOBS = (
    {
        "id": "product-category-sync",
        "job": "run_once",
        "cron": "0,30 9-20 * * 1-6",
        "minute": "0,30",
        "hour": "9-20",
        "day_of_week": "mon-sat",
    },
    {
        "id": "review-reminder",
        "job": "remind",
        "cron": "0 16 * * 1-6",
        "minute": "0",
        "hour": "16",
        "day_of_week": "mon-sat",
    },
    {
        "id": "name-check",
        "job": "check_names",
        "cron": "0 8-21 * * *",
        "minute": "0",
        "hour": "8-21",
        "day_of_week": "*",
    },
    {
        "id": "name-summary",
        "job": "name_summary",
        "cron": "40 17 * * *",
        "minute": "40",
        "hour": "17",
        "day_of_week": "*",
    },
)
