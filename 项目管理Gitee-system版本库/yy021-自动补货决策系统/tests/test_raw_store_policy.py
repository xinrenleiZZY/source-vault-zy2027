import json
from datetime import date

from app.services.raw_retention import CAPTURE_RETENTION_DAYS
from app.services import raw_store
from app.services.raw_store import _write_archive, prepare_raw_item


def test_failure_response_is_externalized():
    body = {"success": False, "message": "upstream failed", "data": None}
    item = prepare_raw_item(
        "profit_report",
        body,
        status_code=400,
        fetch_date=date(2026, 12, 2),
    )

    assert item["capture_reason"] == "failure"
    assert item["response_raw"] is None
    assert item["_archive_body"] == body
    assert item["archive_path"].endswith(".json")
    assert item["is_truncated"] is True
    assert item["body_bytes"] > 0
    assert len(item["content_hash"]) == 64


def test_high_volume_success_metadata_does_not_store_full_body():
    body = {"success": True, "data": [{"asin": "B000TEST01"}], "total": 1}
    item = prepare_raw_item(
        "showOnline",
        body,
        fetch_date=date(2026, 12, 2),
        capture_reason="success_metadata",
    )

    assert item["capture_reason"] == "success_metadata"
    assert item["is_truncated"] is True
    assert item["response_raw"]["capture"] == "metadata_only"
    assert item["response_raw"]["data_count"] == 1
    assert "data" not in item["response_raw"]


def test_large_success_sample_is_prepared_for_file_archive(tmp_path):
    body = {"success": True, "data": [{"value": "x" * 300000}]}
    item = prepare_raw_item(
        "showOnline",
        body,
        fetch_date=date(2026, 12, 2),
        capture_reason="success_sample",
    )

    assert item["capture_reason"] == "success_sample"
    assert item["is_truncated"] is True
    assert item["archive_path"].endswith(".json")
    assert item["response_raw"] is None
    relative_path = item["_archive_relative_path"]

    _write_archive(item, str(tmp_path))
    archived = tmp_path.joinpath(*relative_path.split("/"))
    assert archived.exists()
    with archived.open("r", encoding="utf-8") as handle:
        assert json.load(handle) == body
    assert "_archive_body" not in item


def test_archive_failure_never_falls_back_to_database(monkeypatch):
    body = {"success": True, "data": [{"value": "x" * 300000}]}
    item = prepare_raw_item(
        "showOnline",
        body,
        fetch_date=date(2026, 12, 2),
        capture_reason="success_sample",
    )

    def fail_write(*_args, **_kwargs):
        raise OSError("archive volume unavailable")

    monkeypatch.setattr(raw_store, "_write_archive", fail_write)
    failed = raw_store._archive_items([item])

    assert failed == [item]
    assert item["response_raw"] is None
    assert item["_archive_body"] == body
    assert item["_archive_body_bytes"]
    assert item["archive_path"].endswith(".json")


def test_retention_policy_prioritizes_failures_and_drops_metadata_quickly():
    assert CAPTURE_RETENTION_DAYS["failure"] == 180
    assert CAPTURE_RETENTION_DAYS["schema_anomaly"] == 180
    assert CAPTURE_RETENTION_DAYS["success_metadata"] == 7
    assert CAPTURE_RETENTION_DAYS["success_sample"] == 30
