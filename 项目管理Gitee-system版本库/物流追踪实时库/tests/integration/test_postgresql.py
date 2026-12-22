"""PostgreSQL 集成测试：仅在显式提供测试库连接串时运行。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import migrate
from app.bootstrap import build_container
from app.config import Settings
from app.import_legacy import import_legacy_sqlite
from app.models.entities import BitableField, BitableRecord, CostQuery, HistoryQuery
from app.server import create_app
from tests.conftest import AUTH_HEADERS, PUSH_HEADERS, push_body, sample_record, seed

DATABASE_URL = os.environ.get("LOGISTICS_TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="未设置 LOGISTICS_TEST_DATABASE_URL，跳过 PostgreSQL 集成测试",
)


@pytest.fixture
def postgres_settings(tmp_path: Path) -> Settings:
    migrate.prepare_postgresql(DATABASE_URL, auto_migrate=True)
    conn = migrate.connect_postgresql(DATABASE_URL)
    try:
        with conn.transaction():
            conn.execute(
                "TRUNCATE TABLE meta, shipment_items, logistics_history, "
                "import_batches, push_batches, data_requests, cost_sync_runs, "
                "cost_records, cost_field_values, cost_fields RESTART IDENTITY CASCADE"
            )
    finally:
        conn.close()
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="dev",
        db_backend="postgresql",
        database_url=DATABASE_URL,
        db_path=tmp_path / "legacy.db",
        log_dir=tmp_path / "logs",
        import_dir=tmp_path / "excel",
        api_token="test-token",
        push_token="test-push-token",
        auto_migrate=True,
    )


def test_postgresql_migrations_and_repository_round_trip(postgres_settings: Settings) -> None:
    container = build_container(postgres_settings)
    assert container.repository.schema_version() == migrate.expected_postgresql_version()

    seed(container, count=2)
    rows, total = container.repository.query_history(
        HistoryQuery(conditions=["asin = ?"], params=["B000000001"], page=1, page_size=10)
    )
    assert total == 1
    assert rows[0].asin == "B000000001"
    assert container.repository.counts().total_records == 2


def test_postgresql_api_push_and_cost_query(postgres_settings: Settings) -> None:
    container = build_container(postgres_settings)
    container.repository.sync_cost_snapshot(
        [BitableField(field_name="品名"), BitableField(field_name="SKU")],
        [
            BitableRecord(
                record_id="rec-pg-1",
                fields={"品名": "苹果_测试", "SKU": "abc-1"},
                raw={"record_id": "rec-pg-1"},
            )
        ],
        trigger_type="test",
        run_id="pg-costs",
    )
    contains = container.repository.query_costs(
        CostQuery(filters={"品名": "苹果_"}, match_mode="contains")
    )
    exact = container.repository.query_costs(
        CostQuery(filters={"SKU": "ABC-1"}, match_mode="exact")
    )
    assert contains.total == 1
    assert exact.total == 1
    app = create_app(postgres_settings, container=container)
    with TestClient(app) as client:
        pushed = client.post(
            "/api/v1/records/push",
            json=push_body(sample_record(), push_id="pg-push-1"),
            headers=PUSH_HEADERS,
        )
        assert pushed.status_code == 200
        assert pushed.json()["data"]["inserted"] == 1

        duplicate = client.post(
            "/api/v1/records/push",
            json=push_body(sample_record(), push_id="pg-push-1"),
            headers=PUSH_HEADERS,
        )
        assert duplicate.json()["data"]["duplicated"] is True
        assert client.get("/readyz").json()["database"] == "ok"
        assert client.get("/api/v1/summary", headers=AUTH_HEADERS).status_code == 200


def test_sqlite_legacy_import_preserves_latest_rows(
    postgres_settings: Settings, tmp_path: Path
) -> None:
    sqlite_settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="dev",
        db_backend="sqlite",
        db_path=tmp_path / "legacy.db",
        log_dir=tmp_path / "legacy-logs",
        import_dir=tmp_path / "legacy-excel",
        auto_migrate=True,
    )
    source = build_container(sqlite_settings)
    seed(source, count=3)

    result = import_legacy_sqlite(
        sqlite_settings.db_path,
        postgres_settings.database_url_value,
        replace=True,
    )
    assert result.table_counts["shipment_items"] == 3
    assert result.table_counts["logistics_history"] == 3

    target = build_container(postgres_settings)
    assert target.repository.counts().total_records == 3
    assert target.repository.counts().total_file_rows == 3
