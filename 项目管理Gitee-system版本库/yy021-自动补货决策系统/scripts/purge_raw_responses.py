# -*- coding: utf-8 -*-
"""原始接口响应保留策略（Phase 3 / B-07）

默认 **dry-run：只统计不删数据**；必须显式加 --yes 才会执行。

用法：
    python scripts/purge_raw_responses.py                                  # 分级策略，只统计
    python scripts/purge_raw_responses.py --archive --yes                  # 分级归档后删除
    python scripts/purge_raw_responses.py --mode uniform --days 90 --yes   # 统一保留天数
"""
import argparse
import asyncio
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import raw_retention

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


async def main() -> int:
    parser = argparse.ArgumentParser(description="api_raw_responses 保留策略（默认 dry-run）")
    parser.add_argument("--mode", choices=("policy", "uniform"), default="policy",
                        help="policy=按抓取原因分级；uniform=所有记录统一保留天数")
    parser.add_argument("--days", type=int, default=raw_retention.DEFAULT_RETENTION_DAYS,
                        help="uniform 模式的统一保留天数")
    parser.add_argument("--archive", dest="archive", action="store_true", default=True,
                        help="先归档成 _archive/*.jsonl 再删除（默认开启）")
    parser.add_argument("--no-archive", dest="archive", action="store_false",
                        help="不归档，直接删除")
    parser.add_argument("--archive-dir", default=raw_retention.DEFAULT_ARCHIVE_DIR)
    parser.add_argument("--yes", action="store_true", help="确认执行（不加则只统计）")
    args = parser.parse_args()

    before = await raw_retention.stats()
    print("治理前:", json.dumps(before, ensure_ascii=False))
    if args.mode == "policy":
        result = await raw_retention.policy_archive_and_purge(
            archive_dir=(args.archive_dir if args.archive else None),
            dry_run=not args.yes,
        )
    else:
        result = await raw_retention.archive_and_purge(
            days=args.days,
            archive_dir=(args.archive_dir if args.archive else None),
            dry_run=not args.yes,
        )
    print("结果:", json.dumps(result, ensure_ascii=False))
    if not args.yes:
        print("（dry-run：未改动数据；确认请加 --yes）")
    print("治理后:", json.dumps(await raw_retention.stats(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
