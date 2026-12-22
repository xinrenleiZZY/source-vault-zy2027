# -*- coding: utf-8 -*-
"""临时验证：生命周期系数应用到预测"""
import asyncio
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.database import async_session_factory
from app.models.product import Product
from app.tasks.calculation_tasks import _forecast_sales, _analyze_sales_history


async def main():
    s = async_session_factory()
    try:
        async with s:
            # 找几个不同生命周期的在售产品
            result = await s.execute(
                select(Product).where(Product.status == True, Product.life_cycle.in_(
                    ["热卖期", "增长期", "下降期", "成熟期", "启动期"]
                ))
            )
            prods = result.scalars().all()
            seen = {}
            for p in prods:
                if p.life_cycle not in seen:
                    seen[p.life_cycle] = p
                if len(seen) >= 5:
                    break
            for lc, p in seen.items():
                history = await _analyze_sales_history(p.asin, s)
                f = await _forecast_sales(p, history, s)
                print(f"{p.asin} | {lc} | 系数={f.get('lifecycle_factor')} | total={f.get('forecast_total')} | 首月={f.get('forecast_months', [{}])[0].get('forecast_qty')} | model={f.get('forecast_model')}")
    finally:
        await s.close()


asyncio.run(main())
