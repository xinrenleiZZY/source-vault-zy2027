# -*- coding: utf-8 -*-
"""临时审计：festival_calendar 年份/日期一致性（用于核对修正结果）"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.database import async_session_factory
from app.models.festival_calendar import FestivalCalendar


def _d(v):
    return v.date() if hasattr(v, "date") else v


async def main():
    s = async_session_factory()
    try:
        async with s:
            rows = (await s.execute(
                select(FestivalCalendar).order_by(FestivalCalendar.id)
            )).scalars().all()
            print(f"总条数: {len(rows)}")
            print("\n== id=324 超级碗 ==")
            for r in rows:
                if r.id == 324 or (r.festival and "超级碗" in r.festival):
                    print(f"id={r.id} festival={r.festival} listing_start={_d(r.listing_start)} "
                          f"festival_date={_d(r.festival_date)} festival_end={_d(r.festival_end)} "
                          f"hot_start_month={r.hot_start_month} hot_end_month={r.hot_end_month} "
                          f"periods={r.festival_periods}")
            print("\n== 全部记录（id / festival / listing_start / festival_date / festival_end）==")
            for r in rows:
                print(f"{r.id}\t{r.festival}\t{_d(r.listing_start)}\t{_d(r.festival_date)}\t{_d(r.festival_end)}")
    finally:
        await s.close()


asyncio.run(main())
