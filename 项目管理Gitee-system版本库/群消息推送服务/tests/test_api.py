"""接口集成测试：用 TestClient + 临时库 + 假网络边界（TS-1/TS-2/TS-4）。"""

from __future__ import annotations

from typing import Any, List

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

import app.feishu as feishu
from app import db
from app.config import settings


class _Resp:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def fake_post_success(url: str, **kwargs: Any) -> _Resp:
    """模拟飞书：token 接口与消息接口都返回成功。"""
    if url.endswith("/auth/v3/tenant_access_token/internal"):
        return _Resp({"code": 0, "tenant_access_token": "tok", "expire": 7200})
    return _Resp({"code": 0, "data": {"message_id": "om_test_1"}})


def test_healthz_ok(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["port"] == settings.app_port
    assert resp.headers.get(settings.run_id_header)


def test_run_id_header_is_preserved_when_provided(client: TestClient) -> None:
    resp = client.get("/healthz", headers={settings.run_id_header: "trace-123"})
    assert resp.headers[settings.run_id_header] == "trace-123"


def test_preview_renders_without_sending(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, sample_rows: List[List[str]]
) -> None:
    monkeypatch.setattr(feishu.requests, "post", fake_post_success)
    before = db.fetchone("SELECT COUNT(*) AS c FROM send_batches")["c"]

    resp = client.post("/api/v1/preview", json=sample_rows)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["worst"] == "high"
    assert data["summary"]["row_count"] == 3
    # 预览不落库
    assert db.fetchone("SELECT COUNT(*) AS c FROM send_batches")["c"] == before


def test_send_broadcast_persists_exactly_one_record(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, sample_rows: List[List[str]]
) -> None:
    """回归测试：群发（多个目标群）每个批次只写一条记录，不再主键冲突丢审计。"""
    monkeypatch.setattr(feishu.requests, "post", fake_post_success)
    before = db.fetchone("SELECT COUNT(*) AS c FROM send_batches")["c"]

    resp = client.post("/api/v1/send", json={"rows": sample_rows, "target": "all"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "sent"
    assert body["data"]["sent_count"] == 2
    assert body["data"]["record_saved"] is True

    assert db.fetchone("SELECT COUNT(*) AS c FROM send_batches")["c"] == before + 1
    row = db.fetchone(
        "SELECT run_id, status, row_count, target_name FROM send_batches ORDER BY id DESC"
    )
    assert row["run_id"] == body["data"]["run_id"]
    assert row["status"] == "sent"
    assert row["row_count"] == 3
    assert "2" in row["target_name"]


def test_send_dry_run_marks_preview(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, sample_rows: List[List[str]]
) -> None:
    monkeypatch.setattr(feishu.requests, "post", fake_post_success)
    resp = client.post("/api/v1/send", json={"rows": sample_rows, "dry_run": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"]["status"] == "preview"
    assert body["data"]["sent"] is False


def test_send_records_failure_when_upstream_rejects(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, sample_rows: List[List[str]]
) -> None:
    def _reject(url: str, **kwargs: Any) -> Any:
        if url.endswith("/auth/v3/tenant_access_token/internal"):
            return fake_post_success(url, **kwargs)
        return type("R", (), {"json": lambda self: {"code": 99992361, "msg": "Invalid receive_id"}})()

    monkeypatch.setattr(feishu.requests, "post", _reject)
    resp = client.post("/api/v1/send", json={"rows": sample_rows})
    body = resp.json()
    assert body["code"] == 1
    assert body["data"]["status"] == "failed"
    row = db.fetchone("SELECT status, error FROM send_batches ORDER BY id DESC")
    assert row["status"] == "failed"
    assert "99992361" in row["error"]


def test_token_guard_protects_v1_and_console(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "api_token", SecretStr("s3cret"))

    assert client.get("/api/v1/config").status_code == 401
    assert client.get("/api/v1/config", headers={"X-API-Token": "s3cret"}).status_code == 200
    assert client.get("/api/ui/summary").status_code == 401
    assert client.get("/api/ui/summary", headers={"X-API-Token": "s3cret"}).status_code == 200


def test_config_endpoint_never_leaks_secrets(client: TestClient) -> None:
    resp = client.get("/api/v1/config")
    assert resp.status_code == 200
    dumped = resp.text
    assert "test-secret" not in dumped
    assert "FEISHU_APP_SECRET" not in dumped
