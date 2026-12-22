"""CLI 入口：`remind` / `check` / `missing` / `weekly`。

退出码（便于任务计划程序判成败）：
- `0` 成功（含"无需处理 / 跳过"）；
- `1` 业务失败（数据脏、写表失败等）；
- `2` 配置或鉴权失败。
"""

from __future__ import annotations

import argparse
from datetime import date

from bootstrap import bootstrap, build_service
from exceptions import ConfigError, DailyIssueError, FeishuAuthError
from models import BaseResponse, RunStatus, TaskName
from utils import configure_console, parse_day, write_stderr, write_stdout

EXIT_OK = 0
EXIT_BUSINESS = 1
EXIT_CONFIG = 2


def build_parser() -> argparse.ArgumentParser:
    """构造命令行解析器。

    Returns:
        解析器。
    """
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="开发部日常问题记录表汇总自动化（每天 4 个定时入口）",
    )
    parser.add_argument("task", choices=[task.value for task in TaskName], help="要执行的任务")
    parser.add_argument(
        "--date",
        default="",
        help="覆盖目标日（YYYY-MM-DD），默认取今天；用于 DRY_RUN 排练",
    )
    parser.add_argument(
        "--refresh-roster",
        action="store_true",
        help="强制刷新群成员缓存（平时只在 remind 时刷新）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """进程入口。

    Args:
        argv: 命令行参数（默认取 `sys.argv`）。

    Returns:
        退出码。
    """
    configure_console()
    args = build_parser().parse_args(argv)
    task = TaskName(args.task)
    today = parse_day(args.date) or date.today()

    try:
        runtime = bootstrap(task, refresh_roster=args.refresh_roster)
        service = build_service(task, runtime)
        response = service.run(today)  # type: ignore[attr-defined]
    except RuntimeError as exc:
        write_stderr(f"[配置错误] {exc}")
        write_stdout(
            BaseResponse.failed(task, str(exc), target_date=today.isoformat()).to_json()
        )
        return EXIT_CONFIG
    except (FeishuAuthError, ConfigError) as exc:
        write_stderr(f"[鉴权/配置失败] {exc}")
        write_stdout(
            BaseResponse.failed(task, str(exc), target_date=today.isoformat()).to_json()
        )
        return EXIT_CONFIG
    except DailyIssueError as exc:
        write_stderr(f"[业务失败] {exc}")
        write_stdout(
            BaseResponse.failed(task, str(exc), target_date=today.isoformat()).to_json()
        )
        return EXIT_BUSINESS

    write_stdout(response.to_json())
    return EXIT_OK if response.status is not RunStatus.FAILED else EXIT_BUSINESS


if __name__ == "__main__":
    raise SystemExit(main())
