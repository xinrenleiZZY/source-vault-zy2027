"""Excel 导入集成测试：批次状态真实反映结果（P0 回归）。"""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from app.bootstrap import Container, build_container
from app.config import Settings
from app.constants import STATUS_FAILED, STATUS_PARTIAL, STATUS_SUCCESS
from app.logging_setup import set_run_id


def _write_workbook(path: Path, rows: list[list[object]]) -> None:
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    for row in rows:
        worksheet.append(row)
    workbook.save(path)


@pytest.fixture
def ingest_env(tmp_path: Path) -> tuple[Container, Path]:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="dev",
        db_backend="sqlite",
        db_path=tmp_path / "data" / "import.db",
        log_dir=tmp_path / "logs",
        import_dir=tmp_path / "excel",
    )
    container = build_container(settings)
    excel_dir = tmp_path / "excel"
    excel_dir.mkdir(parents=True, exist_ok=True)
    return container, excel_dir


def test_import_good_file(ingest_env: tuple[Container, Path]) -> None:
    container, excel_dir = ingest_env
    _write_workbook(
        excel_dir / "物流跟踪表_20260908_120000.xlsx",
        [
            ["品名", "ASIN", "货件单号", "发货量", "预计到港时间"],
            ["正常行", "B0TEST0001", "FBA_OK_1", 10, "9/13"],
        ],
    )
    result = container.ingest.ingest_directory(excel_dir, run_id=set_run_id())
    assert result.status == STATUS_SUCCESS
    assert result.inserted == 1
    batch = container.repository.last_import_batch()
    assert batch is not None
    assert batch.status == STATUS_SUCCESS
    assert batch.run_id
    assert batch.logic_version


def test_import_wrong_header_is_not_silent(ingest_env: tuple[Container, Path]) -> None:
    """表头不对必须变成 failed/partial 并留下告警，而不是静默 0 行。"""
    container, excel_dir = ingest_env
    _write_workbook(
        excel_dir / "表头不对_20260908_120100.xlsx", [["Wrong", "Header", "Only"], ["x", "y", "z"]]
    )
    result = container.ingest.ingest_directory(excel_dir, run_id=set_run_id())
    assert result.status == STATUS_FAILED
    assert result.per_file[0].warnings
    assert result.per_file[0].error
    batch = container.repository.last_import_batch()
    assert batch is not None
    assert batch.status == STATUS_FAILED
    assert batch.error


def test_corrupt_file_records_error_in_db(ingest_env: tuple[Container, Path]) -> None:
    container, excel_dir = ingest_env
    (excel_dir / "损坏文件_20260908_120200.xlsx").write_text("not-an-xlsx", encoding="utf-8")
    result = container.ingest.ingest_directory(excel_dir, run_id=set_run_id())
    assert result.status == STATUS_FAILED
    batch = container.repository.last_import_batch()
    assert batch is not None
    assert batch.status == STATUS_FAILED
    assert batch.error


def test_mixed_files_mark_partial(ingest_env: tuple[Container, Path]) -> None:
    container, excel_dir = ingest_env
    _write_workbook(
        excel_dir / "good_20260908_120000.xlsx",
        [["品名", "ASIN", "货件单号"], ["行", "B0TEST0002", "FBA_OK_2"]],
    )
    (excel_dir / "bad_20260908_120100.xlsx").write_text("broken", encoding="utf-8")
    result = container.ingest.ingest_directory(excel_dir, run_id=set_run_id())
    assert result.status == STATUS_PARTIAL
    assert result.inserted == 1


def test_empty_directory_is_failure(ingest_env: tuple[Container, Path]) -> None:
    container, excel_dir = ingest_env
    result = container.ingest.ingest_directory(excel_dir, run_id=set_run_id())
    assert result.status == STATUS_FAILED
    batch = container.repository.last_import_batch()
    assert batch is not None
    assert batch.error and "没有可导入" in batch.error


def test_dry_run_writes_nothing(ingest_env: tuple[Container, Path]) -> None:
    container, excel_dir = ingest_env
    _write_workbook(
        excel_dir / "物流跟踪表_20260908_120000.xlsx",
        [["品名", "ASIN", "货件单号"], ["行", "B0TEST0003", "FBA_DRY_1"]],
    )
    result = container.ingest.ingest_directory(excel_dir, run_id=set_run_id(), dry_run=True)
    assert result.dry_run is True
    assert container.repository.counts().total_records == 0
    assert container.repository.last_import_batch() is None
