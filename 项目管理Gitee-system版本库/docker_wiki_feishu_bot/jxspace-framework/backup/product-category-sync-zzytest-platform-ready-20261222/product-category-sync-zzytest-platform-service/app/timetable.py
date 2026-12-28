"""定时表（周一至周六，用户 2026-12-22 定）。

- `run_once`：9:00–20:30 每半小时跑一轮新品分类（21:00 不跑）。
- `remind`：17:30 审核提醒（审核状态为空、其余列填完的行 @ 孙玥）。

纯常量、不依赖 APScheduler，单测可以直接断言。
"""

from __future__ import annotations

__all__ = ["CRON_JOBS", "TIMEZONE"]

TIMEZONE = "Asia/Shanghai"
CRON_JOBS = (
    {
        "id": "product-category-sync-zzytest-platform",
        "job": "run_once",
        "minute": "0,30",
        "hour": "9-20",
        "day_of_week": "mon-sat",
    },
    {
        "id": "product-category-sync-zzytest-platform-review-reminder",
        "job": "remind",
        "minute": "30",
        "hour": "17",
        "day_of_week": "mon-sat",
    },
)
