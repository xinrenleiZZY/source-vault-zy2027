"""命令行入口：serve / import-xlsx / migrate / doctor / version。

约定（CR-7.1）：stdout 只输出机器可读结果（JSON），日志一律走 stderr / 文件。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from app import __version__
from app import migrate as migrate_module
from app.bootstrap import build_container, instance_lock_path
from app.clients.lock import SingleInstanceLock
from app.config import ConfigError, Settings, load_settings
from app.constants import LOGIC_VERSION, STATUS_FAILED, STATUS_SUCCESS
from app.import_legacy import import_legacy_sqlite
from app.logging_setup import LoggingConfig, configure_logging, get_logger, set_run_id
from app.server import main as run_server

logger = get_logger("logistics.cli")

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_CONFIG = 2


def _emit(payload: object) -> None:
    """机器可读结果输出（唯一允许写 stdout 的场合）。"""
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")


def _prepare(action: str) -> tuple[Settings | None, int]:
    """加载配置并初始化日志，返回 (settings, exit_code)。"""
    try:
        settings = load_settings(require_tokens=action == "serve")
    except ConfigError as exc:
        print(f"[配置错误] {exc}", file=sys.stderr, flush=True)
        return None, EXIT_CONFIG
    configure_logging(
        LoggingConfig(
            level=settings.log_level,
            log_dir=settings.log_dir,
            max_bytes=settings.log_max_bytes,
            backup_count=settings.log_backup_count,
        )
    )
    set_run_id()
    return settings, EXIT_OK


def command_serve(args: argparse.Namespace) -> int:
    _, code = _prepare("serve")
    if code != EXIT_OK:
        return code
    return run_server(port=args.port)


def command_import_xlsx(args: argparse.Namespace) -> int:
    settings, code = _prepare("import-xlsx")
    if code != EXIT_OK or settings is None:
        return code
    directory = Path(args.dir) if args.dir else settings.import_dir
    container = build_container(settings)
    run_id = set_run_id()
    try:
        result = container.ingest.ingest_directory(
            directory,
            run_id=run_id,
            reset=args.reset,
            dry_run=args.dry_run,
            data_date=args.data_date,
        )
    except KeyboardInterrupt:  # pragma: no cover - 交互式中断
        logger.warning("导入被用户中断")
        _emit({"status": STATUS_FAILED, "error": "用户中断", "run_id": run_id})
        return EXIT_FAILED
    except Exception as exc:
        logger.error("导入失败：%s", exc, exc_info=True)
        _emit({"status": STATUS_FAILED, "error": str(exc), "run_id": run_id})
        return EXIT_FAILED
    _emit(result.model_dump())
    return EXIT_OK if result.status == STATUS_SUCCESS else EXIT_FAILED


def command_migrate(args: argparse.Namespace) -> int:
    settings, code = _prepare("migrate")
    if code != EXIT_OK or settings is None:
        return code
    try:
        if settings.db_backend == "postgresql":
            result = migrate_module.migrate_postgresql(
                settings.database_url_value,
                connect_timeout_seconds=settings.database_connect_timeout_seconds,
            )
        else:
            result = migrate_module.migrate(settings.db_path)
    except Exception as exc:
        logger.error("迁移失败：%s", exc, exc_info=True)
        _emit({"status": STATUS_FAILED, "error": str(exc)})
        return EXIT_FAILED
    if settings.db_backend == "postgresql":
        version = migrate_module.verify_postgresql(
            settings.database_url_value,
            connect_timeout_seconds=settings.database_connect_timeout_seconds,
        )
    else:
        version = migrate_module.verify(settings.db_path)
    payload: dict[str, object] = {
        "status": STATUS_SUCCESS,
        "db_backend": settings.db_backend,
        "database": settings.database_public_name,
        "from_version": result.from_version,
        "to_version": result.to_version,
        "applied": result.applied,
        "current_version": version,
    }
    if settings.db_backend == "sqlite":
        payload["db_path"] = str(settings.db_path)
    _emit(payload)
    return EXIT_OK


def command_sync_feishu(args: argparse.Namespace) -> int:
    settings, code = _prepare("sync-feishu")
    if code != EXIT_OK or settings is None:
        return code
    if not settings.feishu_sync_configured:
        _emit(
            {
                "status": STATUS_FAILED,
                "error": "飞书同步配置不完整，请检查 FEISHU_APP_ID/SECRET/APP_TOKEN/TABLE_ID",
            }
        )
        return EXIT_CONFIG
    container = build_container(settings)
    run_id = set_run_id()
    try:
        result = container.costs.sync(
            trigger_type="cli" if not args.scheduled else "scheduled",
            run_id=run_id,
        )
    except Exception as exc:
        logger.error("飞书成本表同步失败：%s", exc, exc_info=True)
        _emit({"status": STATUS_FAILED, "error": str(exc), "run_id": run_id})
        return EXIT_FAILED
    _emit(result.model_dump())
    return EXIT_OK


def command_import_sqlite(args: argparse.Namespace) -> int:
    settings, code = _prepare("import-sqlite")
    if code != EXIT_OK or settings is None:
        return code
    if settings.db_backend != "postgresql":
        _emit(
            {
                "status": STATUS_FAILED,
                "error": "导入旧库要求 DB_BACKEND=postgresql",
            }
        )
        return EXIT_CONFIG
    source_path = Path(args.sqlite_path) if args.sqlite_path else settings.db_path
    try:
        migrate_module.prepare_postgresql(
            settings.database_url_value,
            auto_migrate=True,
            connect_timeout_seconds=settings.database_connect_timeout_seconds,
        )
        result = import_legacy_sqlite(
            source_path,
            settings.database_url_value,
            replace=args.replace,
            connect_timeout_seconds=settings.database_connect_timeout_seconds,
        )
    except Exception as exc:
        logger.error("SQLite 数据导入失败：%s", exc, exc_info=True)
        _emit({"status": STATUS_FAILED, "error": str(exc)})
        return EXIT_FAILED
    _emit(
        {
            "status": STATUS_SUCCESS,
            "sqlite_path": str(result.sqlite_path),
            "database": settings.database_public_name,
            "copied_tables": result.copied_tables,
            "copied_rows": result.copied_rows,
            "table_counts": result.table_counts,
            "replaced": result.replaced,
        }
    )
    return EXIT_OK


def command_doctor(args: argparse.Namespace) -> int:
    """自检：配置、结构版本、数据量、单实例锁、导入目录、端口。"""
    settings, code = _prepare("doctor")
    if code != EXIT_OK or settings is None:
        return code
    report: dict[str, object] = {
        "version": __version__,
        "logic_version": LOGIC_VERSION,
        "app_env": settings.app_env,
        "db_backend": settings.db_backend,
        "database": settings.database_public_name,
        "auth_mode": settings.auth_mode,
        "auth_enabled": settings.auth_enabled,
        "import_dir": str(settings.import_dir),
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    problems: list[str] = []
    warnings: list[str] = []

    try:
        if settings.db_backend == "postgresql":
            current = migrate_module.verify_postgresql(
                settings.database_url_value,
                connect_timeout_seconds=settings.database_connect_timeout_seconds,
            )
        else:
            current = migrate_module.verify(settings.db_path)
        report["schema_version"] = current
    except Exception as exc:
        problems.append(f"数据库结构：{exc}")

    try:
        container = build_container(settings, prepare=False)
        counts = container.repository.counts()
        report["counts"] = counts.model_dump()
    except Exception as exc:
        problems.append(f"数据读取：{exc}")

    if not settings.import_dir.exists():
        warnings.append(f"导入目录不存在（仅影响 Excel 导入）：{settings.import_dir}")
    if settings.auth_open:
        warnings.append(
            "鉴权处于临时开放（AUTH_MODE=open）：同网段任何机器都能读写，请尽快切回 token"
        )
    elif not settings.auth_enabled:
        warnings.append("API_TOKEN 未配置：接口完全开放，请在生产环境配置")

    probe = SingleInstanceLock(instance_lock_path(settings.db_path))
    try:
        probe.acquire()
        probe.release()
        report["instance_lock"] = "free"
    except Exception:
        report["instance_lock"] = "busy（服务正在运行）"

    report["problems"] = problems
    report["warnings"] = warnings
    _emit(report)
    # 退出码只反映"故障"（库/结构不可用）；"不推荐的配置"进 warnings，不阻断自检
    return EXIT_FAILED if problems else EXIT_OK


def command_version(_: argparse.Namespace) -> int:
    _emit({"version": __version__, "logic_version": LOGIC_VERSION})
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="logistics", description="物流追踪实时库命令行")
    parser.add_argument("--version", action="version", version=f"logistics-realtime {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="启动 HTTP 服务（单实例、单 worker）")
    serve.add_argument("--port", type=int, default=None, help="覆盖配置中的端口")
    serve.set_defaults(func=command_serve)

    importer = sub.add_parser("import-xlsx", help="一次性导入目录下的物流 Excel")
    importer.add_argument("--dir", default=None, help="物流表目录（默认取 IMPORT_DIR 配置）")
    importer.add_argument("--reset", action="store_true", help="先清空快照/历史/批次再导入")
    importer.add_argument("--dry-run", action="store_true", help="只解析校验，不写库")
    importer.add_argument("--data-date", default=None, help="统一锚点日期 YYYY-MM-DD（补年份用）")
    importer.set_defaults(func=command_import_xlsx)

    migration = sub.add_parser("migrate", help="执行数据库结构迁移")
    migration.set_defaults(func=command_migrate)

    legacy_import = sub.add_parser("import-sqlite", help="把旧 SQLite 数据导入 PostgreSQL")
    legacy_import.add_argument(
        "--sqlite-path", default=None, help="旧库路径（默认取 LOGISTICS_DB_PATH）"
    )
    legacy_import.add_argument(
        "--replace", action="store_true", help="先清空 PostgreSQL 业务表再导入"
    )
    legacy_import.set_defaults(func=command_import_sqlite)

    doctor = sub.add_parser("doctor", help="环境自检")
    doctor.set_defaults(func=command_doctor)

    version = sub.add_parser("version", help="打印版本")
    version.set_defaults(func=command_version)

    feishu = sub.add_parser("sync-feishu", help="立即同步一次飞书多维表格成本表")
    feishu.add_argument("--scheduled", action="store_true", help="按定时任务来源记账")
    feishu.set_defaults(func=command_sync_feishu)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "func", None)
    if handler is None:  # pragma: no cover - argparse required=True 已挡住
        parser.print_help()
        return EXIT_CONFIG
    return int(handler(args))


if __name__ == "__main__":  # pragma: no cover - 手工入口
    raise SystemExit(main())
