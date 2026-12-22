# -*- coding: utf-8 -*-
"""临时检查 inventory_snapshots 表最近快照状态"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import async_session_factory


async def main():
    s = async_session_factory()
    try:
        async with s:
            r = await s.execute(text(
                "select snapshot_date, count(*) as cnt from inventory_snapshots "
                "group by snapshot_date order by snapshot_date desc limit 5"
            ))
            print("最近库存快照:")
            for row in r:
                print(f"  {row.snapshot_date}  {row.cnt} 条")
            r2 = await s.execute(text(
                "select snapshot_date, count(*) as cnt from inventory_snapshots "
                "where asin = 'B0F5PZZJW6' group by snapshot_date order by snapshot_date desc limit 5"
            ))
            print("B0F5PZZJW6 库存快照:")
            for row in r2:
                print(f"  {row.snapshot_date}  {row.cnt} 条")
    finally:
        await s.close()


asyncio.run(main())
