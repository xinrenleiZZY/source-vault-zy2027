# -*- coding: utf-8 -*-
"""临时校验：节日日历年份自更新机制

1) ensure_festival_year_current 初始化/兜底逻辑
2) 定时任务注册与下次触发时间
3) 干跑 +1 年（不落库）确认字段平移正确
"""
import asyncio
import logging
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.engine.Engine").setLevel(logging.WARNING)

from sqlalchemy import select
from app.database import async_session_factory
from app.models.festival_calendar import FestivalCalendar
from app.services.config_service import get_param
from app.services.festival_year_roll import (
    BASE_YEAR_PARAM, FESTIVAL_DATE_FIELDS, _shift_years, ensure_festival_year_current,
)
from app.tasks.scheduler import setup_scheduler


def _d(v):
    return v.date() if hasattr(v, "date") else v


async def main():
    session = async_session_factory()
    try:
        async with session:
            print("== 1) 启动兜底 ==")
            print(await ensure_festival_year_current(session))
            print(f"参数 {BASE_YEAR_PARAM} = {await get_param(session, BASE_YEAR_PARAM)}")

            rows = (await session.execute(
                select(FestivalCalendar).order_by(FestivalCalendar.id)
            )).scalars().all()
            bad = []
            for r in rows:
                for f in FESTIVAL_DATE_FIELDS:
                    v = getattr(r, f)
                    if v is not None and v.year not in (2026, 2027):
                        bad.append((r.id, r.festival, f, _d(v)))
            print(f"库内共 {len(rows)} 行；年份非 2026/2027 的字段数 = {len(bad)} {bad[:5]}")

            print("\n== 3) 干跑 +1 年（不落库）==")
            for r in rows[:4]:
                after = " | ".join(
                    f"{f}:{_d(getattr(r, f))}->{_d(_shift_years(getattr(r, f), 1))}"
                    for f in FESTIVAL_DATE_FIELDS
                )
                print(f"id={r.id}\t{r.festival}\t{after}")
            # 2-29 边界
            print("2-29 边界:", _d(_shift_years(datetime(2024, 2, 29), 2)))
    finally:
        await session.close()

    print("\n== 2) 定时任务 ==")
    sch = setup_scheduler()
    job = sch.get_job("roll_festival_years")
    print(f"job id={job.id} name={job.name}")
    print(f"trigger={job.trigger}")
    print(f"next={job.trigger.get_next_fire_time(None, datetime.now())}")


asyncio.run(main())
