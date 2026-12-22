# -*- coding: utf-8 -*-
import asyncio, json
from datetime import date, timedelta
from sqlalchemy import select
from app.database import async_session_factory
from app.models.sales import SalesData
from app.models.historical_monthly import HistoricalMonthlyStats

ASIN = "B076CD95WM"


async def main():
    async with async_session_factory() as session:
        # 1) 近30天销量明细（sales_data）
        rows = (await session.execute(
            select(SalesData.date, SalesData.sales_qty, SalesData.data_source)
            .where(SalesData.asin == ASIN, SalesData.date >= date.today() - timedelta(days=30))
            .order_by(SalesData.date)
        )).all()
        print("=== sales_data 近30天（最后14条，含今日==昨天） ===")
        for d, q, src in rows:
            print(f"  {d}  qty={q}  src={src}")
        total = sum(r[1] for r in rows)
        avg = round(total / max(len(rows), 1), 2)
        last7 = sum(r[1] for r in rows[-7:])
        prev7 = sum(r[1] for r in rows[-14:-7])
        last = rows[-1][0] if rows else None
        print(f"\n[近30天] 天数={len(rows)} 总={total} 日均={avg}")
        print(f"[近7天]={last7}  [前7天]={prev7}")
        print(f"[最新日期]={last}")

        # 2) 历史月度（historical_monthly）之 上月 / 去年上月 / 去年同月
        hrows = (await session.execute(
            select(HistoricalMonthlyStats).where(HistoricalMonthlyStats.asin == ASIN)
        )).scalars().all()
        print("\n=== historical_monthly（全部） ===")
        for r in sorted(hrows, key=lambda x: (x.month, x.source)):
            print(f"  {r.month} src={r.source} qty={r.sale_quantity} amount={r.sale_amount} gp={r.gross_profit} ad={r.ad_spend} acos={r.acos} sif_bought={r.sif_bought}")

        today = date.today()
        _lm = today.month - 1 or 12
        _ly = today.year - (1 if today.month == 1 else 0)
        _lm_key = f"{_ly}-{_lm:02d}"           # 上月
        _lpm_key = f"{today.year-1}-{_lm:02d}"  # 去年上月
        _lym = f"{today.year-1}-{today.month:02d}"  # 去年同月
        print(f"\n[同比基准] 上月={_lm_key} 去年上月={_lpm_key} 去年同月={_lym}")
        hmap = {(r.month, r.source): r for r in hrows}
        for key in [(_lm_key, "lingxing"), (_lpm_key, "lingxing"), (_lym, "lingxing")]:
            r = hmap.get(key)
            print(f"  {key}: qty={r.sale_quantity if r else None}")


asyncio.run(main())
