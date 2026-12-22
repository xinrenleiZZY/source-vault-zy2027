"""命令行入口测试：version / migrate / doctor / import-xlsx（含 dry-run）。"""

from __future__ import annotations

import json
from pathlib import Path

import openpyxl
import pytest

from app import migrate
from app.handlers import cli
from app.handlers.service_cli import health_ok, port_listening


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """把 CLI 指向临时库与临时日志目录，不受开发机 .env 影响。"""
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("LOGISTICS_DB_PATH", str(tmp_path / "data" / "cli.db"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("IMPORT_DIR", str(tmp_path / "excel"))
    monkeypatch.setenv("API_TOKEN", "cli-token")
    return tmp_path


def _payload(capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    out = capsys.readouterr().out
    return json.loads(out)


def test_version_command(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["version"]) == cli.EXIT_OK
    payload = _payload(capsys)
    assert payload["version"]
    assert str(payload["logic_version"]).startswith("arrival=")


def test_migrate_command_creates_database(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["migrate"]) == cli.EXIT_OK
    payload = _payload(capsys)
    assert payload["status"] == "success"
    db_path = Path(str(payload["db_path"]))
    assert migrate.verify(db_path) == migrate.expected_version()


def test_doctor_command(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["migrate"])
    capsys.readouterr()
    assert cli.main(["doctor"]) == cli.EXIT_OK
    payload = _payload(capsys)
    assert payload["auth_enabled"] is True
    assert payload["schema_version"] == migrate.expected_version()
    assert payload["counts"] == {
        "total_file_rows": 0,
        "total_records": 0,
        "records_with_eta": 0,
        "distinct_asins": 0,
    }


def test_import_xlsx_dry_run_writes_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    excel_dir = cli_env / "excel"
    excel_dir.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["品名", "ASIN", "货件单号", "预计到港时间"])
    sheet.append(["测试", "B0CLI00001", "FBA_CLI_1", "9/13"])
    workbook.save(excel_dir / "物流跟踪表_20260908_120000.xlsx")

    assert cli.main(["import-xlsx", "--dry-run"]) == cli.EXIT_OK
    payload = _payload(capsys)
    assert payload["dry_run"] is True
    assert payload["status"] == "success"

    capsys.readouterr()
    assert cli.main(["doctor"]) == cli.EXIT_OK
    assert _payload(capsys)["counts"]["total_records"] == 0  # type: ignore[index]


def test_import_xlsx_missing_directory_fails(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["import-xlsx", "--dir", str(cli_env / "not-exist")]) == cli.EXIT_FAILED
    payload = _payload(capsys)
    assert payload["status"] == "failed"


def test_import_xlsx_real_import_then_query(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    excel_dir = cli_env / "excel"
    excel_dir.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["品名", "ASIN", "货件单号", "开船时间", "预计到港时间"])
    sheet.append(["测试货", "B0CLI00002", "FBA_CLI_2", "2026-09-01", "2026-09-13"])
    workbook.save(excel_dir / "物流跟踪表_20260908_120000.xlsx")

    assert cli.main(["import-xlsx"]) == cli.EXIT_OK
    payload = _payload(capsys)
    assert payload["inserted"] == 1
    assert payload["run_id"]


def test_port_probe_helpers_are_safe() -> None:
    # 7650 上可能有服务在跑，这里只验证探针本身不抛异常
    assert isinstance(port_listening(7650, timeout=0.2), bool)
    assert isinstance(health_ok(7650), bool)
