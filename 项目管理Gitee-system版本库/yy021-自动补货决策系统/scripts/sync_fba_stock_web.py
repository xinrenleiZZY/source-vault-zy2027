# -*- coding: utf-8 -*-
"""FBA 库存快照同步（领星网页 API showOnline 主通道）

用途：领星 MCP（query_fba_valid_list / get_fba_stock_list）Key 失效或限流时，
用网页 API showOnline（LX_AUTH_TOKEN，每日销量同步同源通道）全量抓取库存字段兜底，
保证 products / inventory_snapshots 始终有最新库存数据。

字段映射（msku 级 → ASIN，2026-10-20 按领星页面口径修正）：
  afn_fulfillable_quantity      → 可售
  afn_reserved_quantity         → 预留（总）
  reserved_fc_transfers         → 待调仓
  reserved_fc_processing        → 预留（买家订单占用）
  reserved_customerorders       → 预留（仓内处理中预留）
  afn_inbound_shipped_quantity  → 计划入库
  afn_unsellable_quantity       → 不可售
  afn_inbound_working_quantity  → 标发在途
  fnsku                         → FNSKU 编码
  afn_inbound_receiving_quantity → 入库中

products 保存上述全部明细；inventory_snapshots 中：
  fba_inbound          = 标发在途 + 入库中
  fba_inbound_shipped  = 计划入库
两者相加即完整入库链路，避免快照兜底时重复计算。
同 ASIN 多 msku 时取 FBA可售最大的一行（与 listing 导入去重口径一致，避免重复计数）。

用法:
  python scripts/sync_fba_stock_web.py            # 写库
  python scripts/sync_fba_stock_web.py --dry-run  # 只统计
"""
import argparse
import asyncio
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select

from app.database import async_session_factory
from app.models.product import Product
from scripts.daily_sales_snapshot import fetch_all
from app.services.raw_store import flush_raw
from app.services.station_registry import ROUTE_INVENTORY


STOCK_FIELD_MAP = {
    "afn_fulfillable_quantity": "fba_available",
    "afn_reserved_quantity": "fba_reserved",
    "reserved_fc_transfers": "fba_fc_transfers",
    "reserved_fc_processing": "fba_fc_processing",
    "reserved_customerorders": "fba_customerorders",
    "afn_inbound_shipped_quantity": "fba_inbound_shipped",
    "afn_unsellable_quantity": "fba_unsellable",
    "afn_inbound_working_quantity": "fba_inbound_working",
    "afn_inbound_receiving_quantity": "fba_inbound_receiving",
}


def _to_int(v):
    try:
        return int(float(v)) if v is not None else 0
    except (ValueError, TypeError):
        return 0


def fetch_all_stock_web() -> list:
    """showOnline 全量抓取（经领星 API 服务站一次拉全量）"""
    items, _total = fetch_all(1, station_route=ROUTE_INVENTORY)
    return items


def extract_stock(items: list) -> dict:
    """msku 级 → ASIN 级库存：FBA可售大为基础 + 列级非0合并

    同一 ASIN 多 msku 时，以 FBA可售最大的一行为基础，
    基础行为 0 的数值列取其他在售行的非 0 值合并（如 elf hat 可售75/在途0
    + jingle bell hat 可售0/在途521 → 合并可售75/在途521，不丢在途数据）。
    """
    from utils.asin_merge import merge_asin_records

    agg: dict = {}
    for it in items:
        asin = (it.get("asin") or "").strip()
        if not asin:
            continue
        stock = {"asin": asin, "msku": it.get("msku"), "fnsku": it.get("fnsku")}
        for src, dst in STOCK_FIELD_MAP.items():
            stock[dst] = _to_int(it.get(src))
        agg[asin] = merge_asin_records(agg.get(asin), stock, vol_key="fba_available") or stock
    return agg


async def sync_fba_stock_web(dry_run: bool = False) -> int:
    """网页 API 兜底同步；返回写入条数（0 表示无可写数据/失败）"""
    print("开始拉取领星 showOnline 全量库存（网页 API 兜底通道）...")
    # fetch_all_stock_web 内部使用同步 HTTP 请求且服务端超时可达 600 秒；
    # 卸载到线程，避免库存同步阻塞 Uvicorn 事件循环（进而拖垮 SSO、健康检查等全部 API）。
    from scripts.show_online_shared import get_shared_show_online_items

    shared = await asyncio.to_thread(
        get_shared_show_online_items, preferred_route=ROUTE_INVENTORY,
    )
    items = shared["items"]
    stocks = extract_stock(items)
    print(
        f"showOnline 返回 {len(items)} 条, 去重 {len(stocks)} 个 ASIN"
        f"（{'复用共享缓存' if shared.get('cache_hit') else '新抓取'}）"
    )
    if not stocks:
        print("[WARN] showOnline 未返回库存数据")
        return 0

    # 抽检样例
    for a in ("B0CXHTDX97", "B01FS7W9MQ"):
        if a in stocks:
            st = stocks[a]
            print(
                f"  样例 {a}: 可售={st['fba_available']} 预留={st['fba_reserved']} "
                f"计划入库={st['fba_inbound_shipped']} 标发在途={st['fba_inbound_working']} "
                f"入库中={st['fba_inbound_receiving']}"
            )

    if dry_run:
        return len(stocks)

    today = date.today()
    # 只同步 products 中已存在的 ASIN（避免删除的/外部的 ASIN 触发外键或重新引入，
    # 如 B0DHTJZ2YC 等已删除产品仍出现在 showOnline）
    async with async_session_factory() as s:
        exist = (await s.execute(
            select(Product.asin).where(Product.asin.in_(list(stocks.keys())))
        )).scalars().all()
    exist_set = set(exist)
    stocks = {a: st for a, st in stocks.items() if a in exist_set}
    print(f"过滤后写入 {len(stocks)} 个 ASIN（products 中存在）")
    if not stocks:
        return 0

    # Phase 1 / G-17：改为 db_bulk 分块短事务（按 asin 升序 + lock_timeout + 死锁重试），
    # 不再用"单事务逐行 UPDATE 4767 行"，也不再分两步做"清快照 → 写快照"。
    from app.services.db_bulk import replace_inventory_snapshot, update_products_fba_stock

    written = await update_products_fba_stock(async_session_factory, stocks)
    snap = await replace_inventory_snapshot(
        async_session_factory, today,
        {a: {"fba_available": st["fba_available"],
             "fba_reserved": st["fba_reserved"],
             # 快照两列保持互斥：fba_inbound=标发在途+入库中，fba_inbound_shipped=计划入库
             "fba_inbound": st["fba_inbound_working"] + st["fba_inbound_receiving"],
             "fba_inbound_shipped": st["fba_inbound_shipped"]}
         for a, st in stocks.items()},
    )
    print(f"已写入 products FBA 库存 {written} 行、inventory_snapshots {snap} 条（{today}，网页API）")
    await flush_raw()
    return written


def main_cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只统计不写库")
    args = parser.parse_args()
    asyncio.run(sync_fba_stock_web(args.dry_run))


if __name__ == "__main__":
    main_cli()
