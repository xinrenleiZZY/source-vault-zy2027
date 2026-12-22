# -*- coding: utf-8 -*-
"""Apply retention cleanup and migrate large response values to the NAS."""
import argparse
import json
import logging
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules import config, data_store  # noqa: E402


def _migrate_shard(args):
    (
        shard_index,
        workers,
        days,
        threshold_bytes,
        batch_size,
        tables,
    ) = args
    return data_store.migrate_recent_large_fields(
        days=days,
        threshold_bytes=threshold_bytes,
        batch_size=min(max(1, batch_size // max(1, workers)), 200),
        tables=tables or None,
        shard_count=workers,
        shard_index=shard_index,
    )


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Cleanup expired API snapshots and migrate large data to NAS"
    )
    parser.add_argument("--cleanup", action="store_true")
    parser.add_argument("--migrate", action="store_true")
    parser.add_argument("--vacuum", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--days", type=int, default=config.DATA_RETENTION_DAYS)
    parser.add_argument(
        "--threshold-bytes",
        type=int,
        default=config.DATA_EXTERNAL_THRESHOLD_BYTES,
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=config.DATA_MAINTENANCE_BATCH_SIZE,
    )
    parser.add_argument("--table", action="append", default=[])
    parser.add_argument("--shard-count", type=int, default=1)
    parser.add_argument("--shard-index", type=int, default=0)
    # 大字段单条可能有几十 MB；默认 2 路并行可显著降低主机内存峰值。
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    if not args.cleanup and not args.migrate and not args.vacuum:
        parser.error("至少指定 --cleanup、--migrate 或 --vacuum")
    if args.apply and not config.DATA_EXTERNAL_ENABLED and args.migrate:
        raise SystemExit("DATA_EXTERNAL_ENABLED=false，不能执行大字段迁移")

    schema = data_store.migrate_schema_all()
    report = {
        "schema": "lx-data-maintenance-v1",
        "apply": bool(args.apply),
        "days": args.days,
        "threshold_bytes": args.threshold_bytes,
        "tables": schema,
    }
    print(json.dumps(report, ensure_ascii=False))

    if not args.apply:
        print("Dry run: specify --apply to execute cleanup/migration.")
        return

    if args.cleanup:
        report["cleanup"] = data_store.purge_expired_records(
            days=args.days,
            batch_size=args.batch_size,
        )
        print(json.dumps(report["cleanup"], ensure_ascii=False))
    if args.migrate:
        workers = max(1, int(args.workers or 1))
        if workers == 1:
            report["migration"] = data_store.migrate_recent_large_fields(
                days=args.days,
                threshold_bytes=args.threshold_bytes,
                batch_size=min(max(1, args.batch_size // 5), 200),
                tables=args.table or None,
                shard_count=args.shard_count,
                shard_index=args.shard_index,
            )
        else:
            jobs = [
                (
                    index,
                    workers,
                    args.days,
                    args.threshold_bytes,
                    args.batch_size,
                    args.table,
                )
                for index in range(workers)
            ]
            with ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
            ) as executor:
                parts = list(executor.map(_migrate_shard, jobs))
            report["migration"] = {
                "migrated": sum(int(item.get("migrated", 0)) for item in parts),
                "bytes": sum(int(item.get("bytes", 0)) for item in parts),
                "skipped_small": sum(int(item.get("skipped_small", 0)) for item in parts),
                "workers": workers,
                "parts": parts,
                "cutoff": parts[0].get("cutoff", "") if parts else "",
            }
        print(json.dumps(report["migration"], ensure_ascii=False))

    if args.vacuum:
        report["vacuum"] = data_store.vacuum_full_analyze()
        print(json.dumps(report["vacuum"], ensure_ascii=False))

    if args.output:
        output = os.path.abspath(args.output)
        os.makedirs(os.path.dirname(output), exist_ok=True)
        with open(output, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(f"Report: {output}")


if __name__ == "__main__":
    main()
