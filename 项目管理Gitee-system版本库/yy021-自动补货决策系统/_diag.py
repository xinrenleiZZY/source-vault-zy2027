import asyncio
from sqlalchemy import select
from app.database import async_session_factory
from app.models.product import Product
from app.tasks.calculation_tasks import _analyze_inventory, _calc_festival_window


async def main():
    asin = "B07JY8VMMH"
    async with async_session_factory() as s:
        pm = (await s.execute(select(Product).where(Product.asin == asin))).scalar_one()
        inv = await _analyze_inventory(asin, s)
        print('INV available=', inv.get("available_stock"), 'inventory_days=', inv.get("inventory_days"),
              'recent3=', inv.get("recent_3_days_avg"), 'fba_avail=', inv.get("fba_available"),
              'reserved=', inv.get("fba_reserved"), 'fba_inbound=', inv.get("fba_inbound"),
              'local=', inv.get("local_stock"), 'po=', inv.get("purchase_on_order"),
              'lx_days=', inv.get("fba_available_days"), 'lx_used=', inv.get("lx_used"),
              'data_days=', inv.get("data_days"), 'festival=', pm.festival,
              'product_type=', pm.product_type)
        r3 = inv.get("recent_3_days_avg")
        if r3:
            print('AVAIL/RECENT3=', round(inv["available_stock"]/r3, 1))
        fw = await _calc_festival_window(pm, s, inv)
        if fw:
            print('WINDOW_MONTHS=', fw.get("window_months"), 'baseline=', fw.get("baseline"),
                  'g=', fw.get("g"), 'this30=', fw.get("this_year_30d"), 'last30=', fw.get("last_year_30d"))
            print('WINDOW_EST=', fw.get("window_estimate"), 'sold_in_window=', fw.get("sold_in_window"),
                  'remaining=', fw.get("remaining"), 'win_start=', fw.get("win_start"), 'win_end=', fw.get("win_end"),
                  'hot_end_month=', fw.get("hot_end_month"))
            wd = (fw.get("win_end") - fw.get("win_start")).days + 1
            daily = fw.get("window_estimate") / wd
            print('WIN_DAYS=', wd, 'WIN_DAILY=', round(daily, 2), 'AVAIL/WIN_DAILY=', round(inv["available_stock"]/daily, 1))
        else:
            print('NO FESTIVAL WINDOW')


asyncio.run(main())
