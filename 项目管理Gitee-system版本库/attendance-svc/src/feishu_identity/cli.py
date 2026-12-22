from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_config
from .sync_service import NameSyncService


DEFAULT_CONFIG = Path("config/feishu_identity.json")


def _sync(args) -> int:
    project_root = Path(args.project_root).resolve()
    config = load_config(project_root / args.config)
    service = NameSyncService(config, project_root)
    result = service.run(dry_run=not args.apply)
    print(
        json.dumps(
            {
                "dry_run": result.dry_run,
                "company_employee_count": result.company_employee_count,
                "name_found_count": result.name_found_count,
                "matched_count": result.matched_count,
                "updated_count": result.updated_count,
                "unmatched_count": len(result.unmatched),
                "missing_feishu_names": len(result.missing_feishu_names),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 2 if result.unmatched or result.missing_feishu_names else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="feishu_identity")
    parser.add_argument("--project-root", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)
    sync_parser = subparsers.add_parser(
        "sync",
        help="fetch open_ids from the company system and refresh Feishu names",
    )
    sync_parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    mode = sync_parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", default=True)
    mode.add_argument("--apply", action="store_true")
    sync_parser.set_defaults(handler=_sync)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
