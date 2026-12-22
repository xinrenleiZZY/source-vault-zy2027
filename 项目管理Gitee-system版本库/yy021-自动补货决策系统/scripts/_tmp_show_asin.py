# -*- coding: utf-8 -*-
"""临时：查看 B01FS7W9MQ 销售统计数据"""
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
            r = await s.execute(text(
                "select * from sales_statistics_reports where asin = 'B01FS7W9MQ'"
            ))
            row = r.fetchone()
            if not row:
                print("未找到 B01FS7W9MQ 销售统计记录")
                return
            cols = [c[0] for c in r.cursor.description]
            data = dict(zip(cols, row))

            print(f"=== B01FS7W9MQ 销售统计 ===")
            print(f"品名: {data['product_name']}")
            print(f"统计区间: {data['stat_start_date']} ~ {data['stat_end_date']}")
            print(f"抓取日期: {data['fetch_date']}")
            print(f"币种: {data['currency_code']}  icon: {data['icon']}")
            print(f"售价: {data['total_value']}  (survey: {data['total_survey_value']})")
            print(f"均价: {data['avg_total_value']}  (survey: {data['avg_total_survey_value']})")
            print(f"ps_id: {data['ps_id']}  spu: {data['spu']}  spu_name: {data['spu_name']}")
            print(f"开发人: {data['developer']}")

            print("\n--- 库存 inventory ---")
            inv = json.loads(data['inventory_json'] or '{}')
            for k, v in inv.items():
                print(f"  {k} = {v}")

            print("\n--- 趋势 trend_data ---")
            td = json.loads(data['trend_data_json'] or '{}')
            print(json.dumps(td, ensure_ascii=False, indent=2)[:800])

            print("\n--- 站点/卖家 ---")
            print(f"marketplace: {data['marketplace_json']}")
            print(f"seller_name: {data['seller_name_json']}")
            print(f"category: {data['category_text_json']}")
            print(f"parent_asin: {data['parent_asin_json']}")

            print("\n--- 本地SKU/品名 ---")
            print(f"local_sku: {data['local_sku_json']}")
            print(f"local_name: {data['local_name_json']}")
            print(f"local_info: {data['local_info_json']}")

            print("\n--- 标签 ---")
            print(f"global_tags: {data['global_tags_json']}")

            print("\n--- 负责人 ---")
            print(f"principal_name: {data['principal_name_json']}")
            print(f"seller_principal: {data['seller_principal_usernames']}")
    finally:
        await s.close()


asyncio.run(main())
