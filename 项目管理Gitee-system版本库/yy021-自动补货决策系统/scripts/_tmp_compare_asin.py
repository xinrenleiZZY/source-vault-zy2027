# -*- coding: utf-8 -*-
"""临时：对比 B01FS7W9MQ products 表字段值 vs 其他数据源"""
import asyncio
import os
import sys
import json
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import async_session_factory


async def main():
    s = async_session_factory()
    try:
        async with s:
            r = await s.execute(text(
                "select asin, product_name, local_name, price, thirty_volume, seven_volume, "
                "yesterday_volume, total_volume, thirty_amount, thirty_spend, "
                "afn_fulfillable_quantity, afn_reserved_quantity, afn_inbound_shipped_quantity, "
                "acos_30d, profit_rate, list_date, product_stage, life_cycle, product_level, "
                "updated_at, created_at "
                "from products where asin = 'B01FS7W9MQ'"
            ))
            row = r.fetchone()
            if not row:
                print("products 表无此 ASIN")
                return
            cols = [c[0] for c in r.cursor.description]
            print("=== products 表 B01FS7W9MQ ===")
            for c, v in zip(cols, row):
                print(f"  {c} = {v}")

            # 最近库存快照
            r = await s.execute(text(
                "select snapshot_date, fba_available, fba_reserved, fba_inbound, "
                "fba_available_days, estimated_daily_sales, purchase_on_order, local_stock "
                "from inventory_snapshots where asin='B01FS7W9MQ' order by snapshot_date desc limit 5"
            ))
            print("\n=== inventory_snapshots 最近5天 ===")
            for row in r:
                print(f"  {row.snapshot_date} | 可售={row.fba_available} 预留={row.fba_reserved} 在途={row.fba_inbound} 可售天数={row.fba_available_days} 日销={row.estimated_daily_sales} 待到货={row.purchase_on_order} 本地={row.local_stock}")

            # 销售统计（inventory 在 inventory_json 里）
            r = await s.execute(text(
                "select stat_start_date, stat_end_date, total_value, fetch_date, inventory_json "
                "from sales_statistics_reports where asin='B01FS7W9MQ'"
            ))
            print("\n=== sales_statistics_reports ===")
            for row in r:
                inv = json.loads(row.inventory_json or '{}')
                print(f"  {row.stat_start_date}~{row.stat_end_date} | 年销={row.total_value} | "
                      f"可售={inv.get('afn_fulfillable_quantity')} 在途={inv.get('afn_inbound_shipped_quantity')} "
                      f"可用={inv.get('usable_inventory')} 建议补={inv.get('stock_up_num')} | 抓取于 {row.fetch_date}")

            # 每日快照
            r = await s.execute(text(
                "select snapshot_date, thirty_volume, seven_volume, yesterday_volume, "
                "thirty_amount, thirty_spend "
                "from daily_sales_snapshots where asin='B01FS7W9MQ' order by snapshot_date desc limit 5"
            ))
            print("\n=== daily_sales_snapshots 最近5天 ===")
            for row in r:
                print(f"  {row.snapshot_date} | 30天={row.thirty_volume} 7天={row.seven_volume} 昨={row.yesterday_volume} 30天额={row.thirty_amount} 30天广告={row.thirty_spend}")
    finally:
        await s.close()


asyncio.run(main())
