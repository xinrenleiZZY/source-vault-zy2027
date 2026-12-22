# -*- coding: utf-8 -*-
"""重算全部新品产品（product_stage=新品 且 在售）

用途：新品评分/门槛口径变更后，对全部新品跑一遍完整计算流程，刷新
      calculation_results（含四维评分、等级、建议量）与步骤溯源。

用法（容器内执行，需与 API 同一镜像/环境）：
    python -m scripts.recalc_new_products
    python -m scripts.recalc_new_products --limit 50            # 只算前50个（试跑）
    python -m scripts.recalc_new_products --dry-run             # 只统计不计算
    python -m scripts.recalc_new_products --concurrency 5       # 并发数（默认5，与调度一致）
    python -m scripts.recalc_new_products --progress-file /app/p_id/recalc_new_progress.json

说明：单个 ASIN 独立 session 计算并提交，失败不影响其他 ASIN；进度实时写入 progress-file。
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
load_dotenv()

from sqlalchemy import select

from app.database import async_session_factory
from app.models.product import Product
from app.services.calc.flow import run_single_calculation

logger = logging.getLogger(__name__)

DEFAULT_CONCURRENCY = 5


def _write_progress(path: str | None, data: dict) -> None:
    """进度落盘（供宿主/接口查询）；写失败不影响计算"""
    if not path:
        return
    try:
        data = dict(data)
        data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        logger.warning("进度写入失败 %s: %s", path, e)


async def recalc_new_products(limit: int | None = None, concurrency: int = DEFAULT_CONCURRENCY,
                              dry_run: bool = False, progress_file: str | None = None) -> dict:
    """重算全部新品（在售），返回统计"""
    started = time.time()
    stats: dict = {
        "stage": "新品", "total": 0, "done": 0, "success": 0, "skipped": 0, "failed": 0,
        "suggest_purchase": 0, "observe": 0, "terminated": 0, "not_triggered": 0,
        "errors": [], "elapsed_sec": 0,
    }
    async with async_session_factory() as session:
        q = select(Product.asin).where(
            Product.status == True,  # noqa: E712
            Product.product_stage == "新品",
        ).order_by(Product.asin)
        if limit:
            q = q.limit(limit)
        asins = list((await session.execute(q)).scalars().all())

    stats["total"] = len(asins)
    print(f"待重算新品: {len(asins)} 个（并发 {concurrency}）", flush=True)
    if dry_run:
        stats["elapsed_sec"] = round(time.time() - started, 1)
        return stats

    _write_progress(progress_file, stats)
    sem = asyncio.Semaphore(max(concurrency, 1))
    lock = asyncio.Lock()

    async def _one(asin: str) -> None:
        async with sem:
            level = None
            error = None
            skipped = False
            try:
                async with async_session_factory() as s:
                    try:
                        result = await run_single_calculation(asin, s)
                        await s.commit()
                        skipped = bool(result.get("skipped"))
                        level = result.get("purchase_level") or (result.get("scoring") or {}).get("purchase_level")
                        if result.get("error"):
                            error = str(result["error"])
                    except Exception as e:  # noqa: BLE001
                        await s.rollback()
                        error = str(e)[:300]
                        logger.error("重算失败 ASIN=%s error=%s", asin, e)
            except Exception as e:  # noqa: BLE001
                error = str(e)[:300]
                logger.error("重算失败(建会话) ASIN=%s error=%s", asin, e)

            async with lock:
                stats["done"] += 1
                if error:
                    stats["failed"] += 1
                    if len(stats["errors"]) < 20:
                        stats["errors"].append(f"{asin}: {error}")
                elif skipped:
                    stats["skipped"] += 1
                else:
                    stats["success"] += 1
                    if level == "建议采购":
                        stats["suggest_purchase"] += 1
                    elif level == "观察":
                        stats["observe"] += 1
                    elif level == "终止":
                        stats["terminated"] += 1
                    elif level == "未触发":
                        stats["not_triggered"] += 1
                if stats["done"] % 20 == 0 or stats["done"] == stats["total"]:
                    stats["elapsed_sec"] = round(time.time() - started, 1)
                    _write_progress(progress_file, stats)
                    print(f"  进度 {stats['done']}/{stats['total']} "
                          f"成功{stats['success']} 跳过{stats['skipped']} 失败{stats['failed']} "
                          f"| 建议采购{stats['suggest_purchase']} 观察{stats['observe']} "
                          f"| {stats['elapsed_sec']}s", flush=True)

    await asyncio.gather(*(_one(a) for a in asins))
    stats["elapsed_sec"] = round(time.time() - started, 1)
    _write_progress(progress_file, stats)
    return stats


def main():
    parser = argparse.ArgumentParser(description="重算全部新品产品")
    parser.add_argument("--limit", type=int, default=0, help="只算前N个（0=全部）")
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY, help="并发数（默认5）")
    parser.add_argument("--dry-run", action="store_true", help="只统计不计算")
    parser.add_argument("--progress-file", type=str, default="", help="进度JSON落盘路径")
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")
    stats = asyncio.run(recalc_new_products(
        limit=args.limit or None, concurrency=args.concurrency,
        dry_run=args.dry_run, progress_file=args.progress_file or None,
    ))
    print(json.dumps(stats, ensure_ascii=False))
    return 0 if stats["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
