# -*- coding: utf-8 -*-
"""临时审计：FestivalTiming 原文（核对超级碗/情人节等原始口径）"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.database import async_session_factory
from app.models.festival_timing import FestivalTiming


async def main():
    s = async_session_factory()
    try:
        async with s:
            rows = (await s.execute(select(FestivalTiming).order_by(FestivalTiming.id))).scalars().all()
            print(f"FestivalTiming 总条数: {len(rows)}")
            for r in rows:
                if r.festival and ("超级碗" in r.festival or "情人节" in r.festival):
                    print(f"\n[id={r.id}] {r.festival}")
                    for f in ("listing_start_raw", "listing_start_json", "festival_time_raw",
                              "festival_time_json", "festival_end_raw", "festival_end_json",
                              "hot_raw", "hot_json"):
                        print(f"  {f}: {getattr(r, f, None)}")
    finally:
        await s.close()


asyncio.run(main())
