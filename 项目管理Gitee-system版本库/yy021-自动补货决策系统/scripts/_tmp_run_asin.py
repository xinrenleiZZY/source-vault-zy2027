# -*- coding: utf-8 -*-
"""临时：对单个 ASIN 执行完整计算并打印每步溯源"""
import asyncio
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import async_session_factory
from app.tasks.calculation_tasks import run_single_calculation


def _fmt(v, maxlen=600):
    if v is None:
        return "None"
    if isinstance(v, (dict, list)):
        try:
            s = json.dumps(v, ensure_ascii=False, default=str)
        except Exception:
            s = str(v)
    else:
        s = str(v)
    return s[:maxlen] + ("..." if len(s) > maxlen else "")


async def main():
    asin = "B0GLYZSL9G"
    s = async_session_factory()
    try:
        async with s:
            result = await run_single_calculation(asin, s)
            await s.commit()
        if "error" in result:
            print(f"计算失败: {result['error']}")
            return
        print(f"===== {asin} 计算完成 =====")
        print(f"产品: {result['product_name']}")
        print(f"生命周期: {result['life_cycle']} | 采购触发: {result['purchase_trigger']}")
        print(f"评分: {result['purchase_score']} | 等级: {result['purchase_level']} | 建议量: {result['suggested_qty']}")
        print(f"可用库存: {result['available_stock']} | 库存天数: {result['inventory_days']} | 补货周期: {result['replenishment_cycle']}")
        print(f"预测总量: {result['forecast_total']}")
        print(f"\n{'='*70}\n步骤溯源:\n{'='*70}")
        for st in result.get("steps", []):
            print(f"\n--- Step {st['step_no']}: {st['step_name']} [{st['status']}] ---")
            print(f"  输入: {_fmt(st['input'])}")
            print(f"  输出: {_fmt(st['output'])}")
            print(f"  原因: {_fmt(st['reason'], 500)}")
    finally:
        await s.close()


asyncio.run(main())
