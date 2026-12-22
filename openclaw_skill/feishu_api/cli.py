from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .app_registry import load_app_registry
from .attendance import AttendanceApi
from .client import FeishuClient


DEFAULT_APP_REGISTRY = Path("config/feishu_apps.json")


def _build_client(args) -> FeishuClient:
    project_root = Path(args.project_root).resolve()
    registry = load_app_registry(project_root / args.app_registry)
    app = registry.get(args.app)
    if app.status != "ACTIVE":
        raise ValueError(f"Feishu app {args.app} is {app.status}")
    return FeishuClient(app)


def _list_apps(args) -> int:
    project_root = Path(args.project_root).resolve()
    registry = load_app_registry(project_root / args.app_registry)
    print(
        json.dumps(
            [app.model_dump() for app in registry.apps],
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _attendance(args) -> int:
    client = _build_client(args)
    api = AttendanceApi(client)
    result = api.list_groups() if args.resource == "groups" else api.list_shifts()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="feishu_api")
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--app-registry", default=str(DEFAULT_APP_REGISTRY))
    subparsers = parser.add_subparsers(dest="command", required=True)

    apps_parser = subparsers.add_parser("apps", help="list configured app bots")
    apps_parser.set_defaults(handler=_list_apps)

    attendance_parser = subparsers.add_parser(
        "attendance",
        help="test Feishu attendance read APIs",
    )
    attendance_parser.add_argument("resource", choices=["groups", "shifts"])
    attendance_parser.add_argument("--app", default="scheduler")
    attendance_parser.set_defaults(handler=_attendance)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
