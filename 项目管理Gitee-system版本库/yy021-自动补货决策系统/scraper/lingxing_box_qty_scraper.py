# -*- coding: utf-8 -*-
"""
领星箱规（单箱数量）爬虫 — product/lists API
数据通道：领星 API 服务站（登录态由服务端注入），服务站不可用时由 lx_station 内部
回退本地 auth-token 直连（无 token/未配 CDP 时明确报错，不再使用硬编码 token）。
用法:
  python scraper/lingxing_box_qty_scraper.py             # 全量抓取+原始落库+清洗
  python scraper/lingxing_box_qty_scraper.py --clean     # 仅清洗
  python scraper/lingxing_box_qty_scraper.py --raw-import # 仅将 JSONL 原始数据全量落库
  python scraper/lingxing_box_qty_scraper.py --import    # 仅导入数据库
"""

import json
import os
import sys
import time
import asyncio
import logging
from decimal import Decimal, InvalidOperation

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:
    pass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P_ID_DIR = os.path.join(BASE_DIR, "p_id")
RAW_JSONL_PATH = os.path.join(P_ID_DIR, "box_qty_raw.jsonl")
BOX_QTY_JSON_PATH = os.path.join(P_ID_DIR, "box_qty_full.json")
PACKAGE_SPECS_JSON_PATH = os.path.join(P_ID_DIR, "package_specs_full.json")
MSKU_JSON_PATH = os.path.join(P_ID_DIR, "msku_id_full.json")

API_URL = "https://huizhixin.lingxing.com/api/product/lists"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def _to_float(v, default=0.0):
    if v in (None, ""):
        return default
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return default


def load_msku_map() -> dict:
    """加载 msku -> ASIN 映射"""
    if not os.path.exists(MSKU_JSON_PATH):
        logger.error(f"产品映射文件不存在: {MSKU_JSON_PATH}")
        return {}
    with open(MSKU_JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    mapping = {}
    for item in data:
        msku = (item.get("msku") or "").strip()
        asin = (item.get("asin") or "").strip()
        if msku and asin:
            mapping[msku] = asin
    logger.info(f"加载 msku->ASIN 映射: {len(mapping)} 条")
    return mapping


def fetch_page(offset: int, length: int = 500) -> dict:
    """调用 product/lists API（经领星 API 服务站，登录态由服务端注入）

    注意:
      1. payload 不能带多余空字段（search_field/status等），否则服务端返回 total=0
      2. 分页参数是 offset/length（page/page_size 被服务端忽略，会重复返回第一页）
      3. 服务站不可用时由 lx_station 内部回退本地 auth-token 直连
    """
    payload = {
        "offset": offset,
        "length": length,
    }
    sys.path.insert(0, BASE_DIR)
    from app.services.lx_station import station_proxy
    from app.services.station_registry import ROUTE_BOX_QUANTITY

    resp = station_proxy(
        url=API_URL,
        body=payload,
        station_route=ROUTE_BOX_QUANTITY,
    )
    try:
        from app.services.raw_store import collect_raw

        collect_raw("product_lists", resp, url=API_URL, method="POST", params=payload)
    except Exception:  # noqa: BLE001
        pass
    if not isinstance(resp, dict) or not resp.get("success"):
        raise RuntimeError(f"领星数据通道[product/lists]调用失败: {str(resp)[:300]}")
    items = [it for it in (resp.get("data") or []) if isinstance(it, dict)]
    total = int(resp.get("total") or len(items))
    return {"list": items, "total": total}


def scrape_all():
    """全量分页请求 -> JSONL"""
    os.makedirs(P_ID_DIR, exist_ok=True)

    first = fetch_page(0)
    total = first.get("total", 0)
    items_first = first.get("list", [])
    per_page = len(items_first) if items_first else 500
    total_pages = (total + per_page - 1) // per_page
    logger.info(f"总数: {total}, 每页: {per_page}, 总页数: {total_pages}")

    count = 0
    all_items = []
    with open(RAW_JSONL_PATH, "w", encoding="utf-8") as f:
        for item in items_first:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
            all_items.append(item)
            count += 1
        logger.info(f"offset=0, 已写入 {count} 条")

        for p in range(1, total_pages):
            time.sleep(0.3)
            offset = p * per_page
            try:
                data = fetch_page(offset)
                items = data.get("list", [])
                for item in items:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
                    all_items.append(item)
                    count += 1
                logger.info(f"offset={offset}, 已写入 {count} 条")
            except Exception as e:
                from app.services.lx_station import is_station_rate_limit_error

                if is_station_rate_limit_error(e):
                    raise
                logger.error(f"offset={offset} 异常: {e}, 跳过")

    logger.info(f"抓取完成! {count} 条 -> {RAW_JSONL_PATH}")
    clean_box_qty()
    return all_items


def clean_box_qty():
    """JSONL -> ASIN: cg_box_pcs + 包装规格（长宽高cm/毛重kg）"""
    if not os.path.exists(RAW_JSONL_PATH):
        logger.error(f"无原始数据: {RAW_JSONL_PATH}")
        return

    msku_map = load_msku_map()
    if not msku_map:
        return

    # 归一化映射（ERP sku 与 listing msku 命名常不一致，如 leavesset vs leaves set）
    import re as _re

    def _norm(s):
        s = (s or "").lower().strip()
        s = _re.sub(r"^yps[\s_-]*", "", s)
        s = _re.sub(r"^sku", "", s)
        s = _re.sub(r"[^a-z0-9]", "", s)
        s = _re.sub(r"\d+$", "", s)
        return s

    norm_map = {}
    for sku, asin in msku_map.items():
        n = _norm(sku)
        if n:
            norm_map.setdefault(n, asin)

    result = {}
    specs = {}
    combo_matched = 0

    with open(RAW_JSONL_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue

            sku = (item.get("sku") or "").strip()
            box_pcs = item.get("cg_box_pcs", 0)
            if not isinstance(box_pcs, int):
                box_pcs = int(box_pcs) if box_pcs else 0

            asin = msku_map.get(sku) or norm_map.get(_norm(sku), "")
            if not asin and item.get("is_combo") == 1:
                sons = item.get("sonProducts") or []
                if sons:
                    son_sku = (sons[0].get("sku") or "").strip()
                    asin = msku_map.get(son_sku, "")
                    if asin:
                        combo_matched += 1

            if not asin:
                continue

            if asin in result:
                if box_pcs > 0 and result[asin] == 0:
                    result[asin] = box_pcs
            else:
                result[asin] = box_pcs

            # 包装规格（成本表按重量计费用）：cg_package_* 单位 cm，cg_product_gross_weight 单位 g
            length_cm = _to_float(item.get("cg_package_length"))
            width_cm = _to_float(item.get("cg_package_width"))
            height_cm = _to_float(item.get("cg_package_height"))
            gross_g = _to_float(item.get("cg_product_gross_weight"))
            weight_kg = round(gross_g / 1000.0, 4) if gross_g > 0 else 0.0
            if weight_kg <= 0 and box_pcs > 0:
                # 缺单件毛重时用箱重折算
                box_weight_kg = _to_float(item.get("cg_box_weight"))
                if box_weight_kg > 0:
                    weight_kg = round(box_weight_kg / box_pcs, 4)
            if asin not in specs and (length_cm > 0 or width_cm > 0 or height_cm > 0 or weight_kg > 0):
                specs[asin] = {
                    "length_cm": length_cm,
                    "width_cm": width_cm,
                    "height_cm": height_cm,
                    "weight_kg": weight_kg,
                }

    with open(BOX_QTY_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(PACKAGE_SPECS_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(specs, f, ensure_ascii=False, indent=2)

    nonzero = sum(1 for v in result.values() if v > 0)
    has_specs = sum(1 for v in specs.values() if any(v.values()))
    logger.info(f"箱规清洗完成!")
    logger.info(f"  匹配 ASIN: {len(result)}")
    logger.info(f"  cg_box_pcs>0: {nonzero}")
    logger.info(f"  包装规格(尺寸/重量): {has_specs}")
    logger.info(f"  组合产品匹配: {combo_matched}")
    logger.info(f"  输出: {BOX_QTY_JSON_PATH}")


async def run_sync() -> int:
    """定时任务完整流程（供 scheduler 每日调用）：抓取 → 原始落库 → 清洗 → 导入数据库

    与 ASIN 基础信息同步一致，归入每日定时爬取维度。
    cg_box_pcs=0 属于正常（ERP 未填写），只更新 >0 的产品。

    并发约定（与 sync_sales_data 等同源同口径）：网络抓取 + 文件清洗放工作线程，
    数据库写入回主事件循环执行，避免跨 loop 连接池冲突。
    """
    items = await asyncio.to_thread(scrape_all)   # 抓取 product/lists + 清洗（只写文件）
    await store_raw_to_db(items)                  # 原始全量 → product_lists_raw
    await import_to_db()                          # 箱规/包装规格 → products
    return len(items)


async def _cli_main() -> None:
    """命令行入口（同 run_sync 的并发约定）"""
    if len(sys.argv) > 1:
        if sys.argv[1] == "--clean":
            clean_box_qty()
        elif sys.argv[1] == "--raw-import":
            await store_raw_to_db()
        elif sys.argv[1] == "--import":
            await import_to_db()
        else:
            print(f"用法: python {sys.argv[0]} [--clean|--raw-import|--import]")
    else:
        items = await asyncio.to_thread(scrape_all)
        await store_raw_to_db(items)


async def store_raw_to_db(items: list | None = None):
    """product/lists 原始全量记录（全字段、不清洗）-> product_lists_raw

    items 为空时从 RAW_JSONL_PATH 读取；本表整体覆盖写入，仅保留最新一份。

    注意：本函数为协程，必须由调用方在主事件循环 await，
    不能在 `asyncio.to_thread` 的工作线程里 `asyncio.run`（跨 loop 连接池冲突）。
    """
    if items is None:
        if not os.path.exists(RAW_JSONL_PATH):
            logger.error(f"无原始数据: {RAW_JSONL_PATH}")
            return
        items = []
        with open(RAW_JSONL_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    items.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    await _async_store_raw(items)


# ── product_lists_raw 宽表逐字段落库辅助 ──
# 接口对整型/数值字段会混用「数字」和「数字字符串」（如 '0'、'10531438'）两种形态，
# 落库前按模型列类型统一转换，避免 asyncpg 类型不匹配。
def _raw_int(v):
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _raw_num(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _raw_row(item: dict, cols: set, int_cols: set, num_cols: set) -> dict:
    """把接口单条记录映射为宽表一行（逐字段；字段名与接口一致，不做加工）"""
    row = {}
    for k, v in item.items():
        if k not in cols:
            continue
        if k in int_cols:
            row[k] = _raw_int(v)
        elif k in num_cols:
            row[k] = _raw_num(v)
        elif isinstance(v, (dict, list)):
            row[k] = v          # JSONB 列原样存储
        elif v is None:
            row[k] = None
        elif isinstance(v, str):
            row[k] = v
        else:
            row[k] = str(v)     # 文本列兜底，避免类型不符
    return row


async def _async_store_raw(items: list):
    sys.path.insert(0, BASE_DIR)
    from sqlalchemy import BigInteger, Integer, Numeric, delete
    from app.database import async_session_factory
    from app.models.product_lists_raw import ProductListsRaw

    model_cols = [c for c in ProductListsRaw.__table__.columns if c.name not in ("id_no", "created_at")]
    cols = {c.name for c in model_cols}
    int_cols = {c.name for c in model_cols if isinstance(c.type, (BigInteger, Integer))}
    num_cols = {c.name for c in model_cols if isinstance(c.type, Numeric)}
    rows = [_raw_row(item, cols, int_cols, num_cols) for item in items]

    session = async_session_factory()
    try:
        async with session:
            await session.execute(delete(ProductListsRaw))
            session.add_all([ProductListsRaw(**row) for row in rows])
            await session.commit()
            logger.info(f"原始数据入库完成: product_lists_raw 覆盖 {len(rows)} 条 / {len(cols)} 字段")
    finally:
        await session.close()


async def import_to_db():
    """箱规按 SKU→ASIN 写入；成本表尺寸/重量按品名从原始表写入。"""
    if not os.path.exists(BOX_QTY_JSON_PATH):
        logger.error(f"箱规数据不存在: {BOX_QTY_JSON_PATH}")
        return

    with open(BOX_QTY_JSON_PATH, "r", encoding="utf-8") as f:
        box_data = json.load(f)

    await _async_import(box_data)
    from app.database import async_session_factory
    from app.services.product_spec_sync import sync_missing_specs_by_product_name

    async with async_session_factory() as session:
        stats = await sync_missing_specs_by_product_name(session)
    logger.info(f"成本表包装规格按品名同步完成: {stats}")


async def _async_import(box_data: dict):
    sys.path.insert(0, BASE_DIR)
    from sqlalchemy import update
    from app.database import async_session_factory
    from app.models.product import Product
    from app.services.sync_locks import PRODUCTS_RESOURCE, sync_resource_guard

    async with sync_resource_guard((PRODUCTS_RESOURCE,), wait_seconds=60) as acquired:
        if not acquired:
            raise RuntimeError("products 写入锁被其他同步任务占用，稍后重试")
        session = async_session_factory()
        try:
            async with session:
                updated = 0
                for asin, box_pcs in sorted(box_data.items()):
                    if box_pcs <= 0:
                        continue
                    await session.execute(
                        update(Product)
                        .where(Product.asin == asin)
                        .values(box_quantity=box_pcs)
                    )
                    updated += 1
                await session.commit()
                logger.info(f"数据库导入完成: box_quantity {updated} 条")
        finally:
            await session.close()


if __name__ == "__main__":
    asyncio.run(_cli_main())
