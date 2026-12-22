"""测试公共夹具：一律使用临时库与临时目录，不连生产库、不依赖真实网络（TS-2）。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.bootstrap import Container, build_container
from app.config import Settings
from app.models.entities import NormalizedRecord
from app.server import create_app

API_TOKEN = "test-token"
PUSH_TOKEN = "test-push-token"
AUTH_HEADERS = {"X-API-Token": API_TOKEN}
PUSH_HEADERS = {"X-API-Token": API_TOKEN, "X-Push-Token": PUSH_TOKEN}


@pytest.fixture(autouse=True)
def _no_developer_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试绝不读开发机 .env（TS-2.3）。

    否则本机 `.env` 的 AUTH_MODE / 路径会泄漏进测试，出现"本机绿、别人红"的假象。
    """
    monkeypatch.setitem(Settings.model_config, "env_file", None)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """显式构造配置，`_env_file=None` 保证不受开发机 .env 影响。"""
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="dev",
        db_backend="sqlite",
        db_path=tmp_path / "data" / "test.db",
        log_dir=tmp_path / "logs",
        import_dir=tmp_path / "excel",
        api_token=API_TOKEN,
        push_token=PUSH_TOKEN,
        enable_docs=True,
        arrival_offset_days=14,
        auto_migrate=True,
    )


@pytest.fixture
def container(settings: Settings) -> Container:
    return build_container(settings)


@pytest.fixture
def client(container: Container) -> Iterator[TestClient]:
    app = create_app(container.settings, container=container)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def open_client(tmp_path: Path) -> Iterator[TestClient]:
    """AUTH_MODE=open 的实例：模拟"临时开放"期间上游不带令牌直接推送。"""
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="prod",
        auth_mode="open",
        db_backend="sqlite",
        api_token="",
        push_token="",
        enable_docs=False,
        db_path=tmp_path / "open" / "open.db",
        log_dir=tmp_path / "open-logs",
        import_dir=tmp_path / "excel",
    )
    app = create_app(settings, container=build_container(settings))
    with TestClient(app) as test_client:
        yield test_client


def push_body(
    *records: dict[str, object],
    source: str = "unit-test",
    push_id: str | None = "push-1",
    data_date: str | None = "2026-09-08",
) -> dict[str, object]:
    return {
        "source": source,
        "push_id": push_id,
        "table_name": "物流跟踪表",
        "data_date": data_date,
        "records": list(records),
    }


def sample_record(**overrides: object) -> dict[str, object]:
    record: dict[str, object] = {
        "品名": "测试品名",
        "ASIN": "B08DNLTQQ3",
        "货件单号": "FBA_TEST_0001",
        "发货量": 117,
        "物流渠道": "义乌-积米极致达",
        "跟踪编号": "876733726978",
        "开船时间": "2026-09-03",
        "预计到港时间": "2026-09-13",
        "是否查验": "否",
    }
    record.update(overrides)
    return record


def seed(container: Container, *, count: int = 3) -> None:
    records = [
        NormalizedRecord(
            shipment_id=f"FBA_SEED_{index:04d}",
            asin=f"B00000000{index}",
            product_name=f"种子商品{index}",
            quantity="10",
            channel="测试渠道",
            tracking_numbers=f"TRACK{index}",
            sailing_date="2026-09-01",
            eta_date=(dt.date(2026, 9, 10) + dt.timedelta(days=index)).isoformat(),
            inspection="否",
        )
        for index in range(count)
    ]
    container.repository.upsert_records(
        records, source_file="seed.xlsx", capture_at="2026-09-08T10:00:00+08:00", run_id="seed-run"
    )
