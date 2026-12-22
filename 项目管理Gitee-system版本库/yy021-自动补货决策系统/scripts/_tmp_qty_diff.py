# -*- coding: utf-8 -*-
"""临时排查：B0GLYZSL9G 建议量 816 vs AI 672 不一致原因"""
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
                "select calc_date, purchase_trigger, purchase_level, purchase_score, base_score, "
                "suggested_qty, batch_plan, forecast_total, forecast_months, "
                "inventory_days, replenishment_cycle, available_stock "
                "from calculation_results where asin = 'B0GLYZSL9G' order by calc_date desc limit 3"
            ))
            print("最近计算结果:")
            for row in r:
                print(f"  {row.calc_date} | trigger={row.purchase_trigger} | level={row.purchase_level} | score={row.purchase_score} | base={row.base_score} | qty={row.suggested_qty}")
                print(f"    forecast_total={row.forecast_total} | days={row.inventory_days} | cycle={row.replenishment_cycle} | stock={row.available_stock}")
                print(f"    forecast_months={str(row.forecast_months)[:400]}")
                print(f"    batch_plan={str(row.batch_plan)[:300]}")

            r = await s.execute(text(
                "select calc_date, eval_type, status, model, input_data, output_data "
                "from ai_evaluations where asin = 'B0GLYZSL9G' order by created_at desc limit 5"
            ))
            print("\n最近 AI 评估:")
            for row in r:
                print(f"  {row.calc_date} | type={row.eval_type} | status={row.status} | model={row.model}")
                try:
                    out = json.loads(row.output_data) if row.output_data else {}
                    print(f"    conclusion={out.get('conclusion')} | suggested_qty={out.get('suggested_qty')}")
                    print(f"    reason={str(out.get('reason'))[:300]}")
                except Exception as e:
                    print(f"    (解析失败: {e})")

            r = await s.execute(text(
                "select product_stage, life_cycle, product_level, list_date, festival, box_quantity, "
                "min_order_qty, profit_rate, acos_30d, price, cost_price "
                "from products where asin = 'B0GLYZSL9G'"
            ))
            row = r.fetchone()
            print(f"\n产品档案: stage={row.product_stage} | life={row.life_cycle} | level={row.product_level} | list={row.list_date} | festival={row.festival}")
            print(f"  box={row.box_quantity} | min_order={row.min_order_qty} | profit_rate={row.profit_rate} | acos={row.acos_30d} | price={row.price} | cost={row.cost_price}")
    finally:
        await s.close()


asyncio.run(main())
