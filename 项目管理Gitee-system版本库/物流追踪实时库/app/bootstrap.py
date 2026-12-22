"""组合根：唯一 import 具体实现的地方（CR-1 / CR-2）。

services 只认 `ports.Repository`，具体 PostgreSQL / SQLite 实现在这里注入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app import migrate
from app.clients.excel import ExcelWorkbookReader
from app.clients.lock import SingleInstanceLock
from app.clients.postgres import PostgresRepository
from app.clients.sqlite import SqliteRepository
from app.config import Settings
from app.services.arrival import ArrivalService
from app.services.costs import CostService
from app.services.ingest import IngestService
from app.services.records import RecordsService

METRIC_KEYS = (
    "requests",
    "errors_4xx",
    "errors_5xx",
    "rate_limited",
    "rejected_too_large",
    "push_rejected_batches",
)


@dataclass
class Container:
    """运行期依赖容器。"""

    settings: Settings
    repository: PostgresRepository | SqliteRepository
    arrival: ArrivalService
    ingest: IngestService
    records: RecordsService
    costs: CostService
    schema_version: int = 0
    metrics: dict[str, int] = field(default_factory=lambda: dict.fromkeys(METRIC_KEYS, 0))


def build_container(
    settings: Settings,
    *,
    prepare: bool = True,
    reader: ExcelWorkbookReader | None = None,
) -> Container:
    """装配容器。`prepare=True` 时顺带完成迁移/版本校验。"""
    repository: PostgresRepository | SqliteRepository
    if settings.db_backend == "postgresql":
        repository = PostgresRepository(
            settings.database_url_value,
            connect_timeout_seconds=settings.database_connect_timeout_seconds,
        )
    else:
        repository = SqliteRepository(settings.db_path)
    version = prepare_database(settings) if prepare else repository.schema_version()
    arrival = ArrivalService(repository, offset_days=settings.arrival_offset_days)
    ingest = IngestService(repository, settings=settings, reader=reader)
    records = RecordsService(repository, arrival=arrival, schema_version=version)
    costs = CostService(repository, settings=settings)
    return Container(
        settings=settings,
        repository=repository,
        arrival=arrival,
        ingest=ingest,
        records=records,
        costs=costs,
        schema_version=version,
    )


def prepare_database(settings: Settings) -> int:
    if settings.db_backend == "postgresql":
        return migrate.prepare_postgresql(
            settings.database_url_value,
            auto_migrate=settings.auto_migrate,
            connect_timeout_seconds=settings.database_connect_timeout_seconds,
        )
    return migrate.prepare(settings.db_path, auto_migrate=settings.auto_migrate)


def instance_lock_path(db_path: Path) -> Path:
    return db_path.with_name(f"{db_path.stem}.lock")


def acquire_instance_lock(settings: Settings) -> SingleInstanceLock:
    lock = SingleInstanceLock(instance_lock_path(settings.db_path))
    lock.acquire()
    return lock


__all__ = [
    "METRIC_KEYS",
    "Container",
    "acquire_instance_lock",
    "build_container",
    "instance_lock_path",
    "prepare_database",
]
