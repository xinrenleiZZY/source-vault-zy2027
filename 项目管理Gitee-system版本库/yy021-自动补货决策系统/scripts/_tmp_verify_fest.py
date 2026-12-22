# -*- coding: utf-8 -*-
"""临时验证：festival_timing 落库与解析结果"""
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
            cnt = (await s.execute(select(FestivalTiming).where(FestivalTiming.id > 0))).scalars().all()
            print(f"总条数: {len(cnt)}")
            targets = ["茶会主题", "超级碗", "谢师周", "母亲节", "跨年", "黑人历史月", "狂欢节"]
            for t in targets:
                row = (await s.execute(
                    select(FestivalTiming).where(FestivalTiming.festival == t)
                )).scalars().first()
                if not row:
                    print(f"\n[{t}] 未找到")
                    continue
                print(f"\n[{t}]")
                print(f"  上架原文: {row.listing_start_raw}")
                print(f"  上架解析: {row.listing_start_json}")
                print(f"  节日原文: {row.festival_time_raw}")
                print(f"  节日解析: {row.festival_time_json}")
                print(f"  结束原文: {row.festival_end_raw}")
                print(f"  结束解析: {row.festival_end_json}")
                print(f"  热卖原文: {row.hot_raw}")
                print(f"  热卖解析: {row.hot_json}")
    finally:
        await s.close()


asyncio.run(main())
