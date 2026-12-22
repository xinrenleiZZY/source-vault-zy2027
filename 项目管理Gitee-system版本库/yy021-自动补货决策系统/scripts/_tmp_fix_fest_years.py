# -*- coding: utf-8 -*-
"""临时脚本：festival_calendar 三日期字段年份归一

需求：上架开售(listing_start)、节日时间(festival_date)、结束时间(festival_end)
      除开目前的 2026 年、2027 年，其他全部改为 2026 年（保留月/日）。
执行后打印修正前后对照，便于核对。
"""
import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.engine.Engine").setLevel(logging.WARNING)

from sqlalchemy import select
from app.database import async_session_factory
from app.models.festival_calendar import FestivalCalendar

KEEP_YEARS = (2026, 2027)
TARGET_YEAR = 2026
FIELDS = ("listing_start", "festival_date", "festival_end")


def _shift(dt, year):
    """把 datetime 的年份改为 year（2-29 落非闰年取 2-28）"""
    if dt is None:
        return None, False
    if dt.year in KEEP_YEARS:
        return dt, False
    try:
        new = dt.replace(year=year)
    except ValueError:
        new = dt.replace(year=year, day=28)
    return new, True


async def main():
    session = async_session_factory()
    try:
        async with session:
            rows = (await session.execute(
                select(FestivalCalendar).order_by(FestivalCalendar.id)
            )).scalars().all()
            print(f"总条数: {len(rows)}")
            changed_rows = 0
            changed_fields = 0
            for r in rows:
                hits = []
                for f in FIELDS:
                    old = getattr(r, f)
                    new, changed = _shift(old, TARGET_YEAR)
                    if changed:
                        setattr(r, f, new)
                        hits.append(f"{f}:{old.date() if hasattr(old, 'date') else old}->{new.date()}")
                        changed_fields += 1
                if hits:
                    changed_rows += 1
                    print(f"id={r.id}\t{r.festival}\t" + " | ".join(hits))
            await session.commit()
            print(f"\n修正完成：{changed_rows} 行 / {changed_fields} 个字段")

            print("\n== 修正后全量（id / festival / listing_start / festival_date / festival_end）==")
            rows = (await session.execute(
                select(FestivalCalendar).order_by(FestivalCalendar.id)
            )).scalars().all()
            for r in rows:
                d = lambda v: v.date() if hasattr(v, "date") else v  # noqa: E731
                print(f"{r.id}\t{r.festival}\t{d(r.listing_start)}\t{d(r.festival_date)}\t{d(r.festival_end)}")
    finally:
        await session.close()


asyncio.run(main())
