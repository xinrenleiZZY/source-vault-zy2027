# -*- coding: utf-8 -*-
"""临时验证：sales_statistics_reports 表是否存储 FBA 库存 inventory 字段"""
import asyncio
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import async_session_factory


async def main():
    s = async_session_factory()
    try:
        async with s:
            # 1. inventory_json 填充率
            r = await s.execute(text(
                "select count(*), count(inventory_json) from sales_statistics_reports"
            ))
            row = r.fetchone()
            print(f"总条数={row[0]}  inventory_json非空={row[1]}")

            # 2. 抽查一条完整 inventory 内容
            r = await s.execute(text(
                "select asin, inventory_json from sales_statistics_reports "
                "where inventory_json is not null and inventory_json != 'null' limit 3"
            ))
            for row in r:
                print(f"\nASIN={row[0]}")
                try:
                    inv = json.loads(row[1])
                    print(f"inventory 字段: {list(inv.keys())}")
                    print(f"afn_fulfillable_quantity={inv.get('afn_fulfillable_quantity')} | "
                          f"afn_inbound_shipped_quantity={inv.get('afn_inbound_shipped_quantity')} | "
                          f"usable_inventory={inv.get('usable_inventory')} | "
                          f"inventory_turnover_days={inv.get('inventory_turnover_days')}")
                except Exception as e:
                    print(f"解析失败: {e} | 原始: {str(row[1])[:200]}")

            # 3. 校验用户贴的字段是否都能取到
            r = await s.execute(text(
                "select asin, inventory_json from sales_statistics_reports "
                "where asin = 'B07K81R16X'"
            ))
            row = r.fetchone()
            if row:
                inv = json.loads(row[1])
                keys = ["afn_fulfillable_quantity", "reserved_fc_transfers", "reserved_fc_processing",
                        "reserved_customerorders", "afn_inbound_shipped_quantity", "afn_unsellable_quantity",
                        "afn_reserved_quantity", "afn_inbound_receiving_quantity", "afn_inbound_working_quantity",
                        "stock_up_num", "fbm_quantity", "usable_inventory", "inventory_turnover_days"]
                print(f"\nB07K81R16X 校验用户列举的 13 个字段:")
                for k in keys:
                    print(f"  {k} = {inv.get(k)}" + ("" if k in inv else "  ← 缺失"))
    finally:
        await s.close()


asyncio.run(main())
