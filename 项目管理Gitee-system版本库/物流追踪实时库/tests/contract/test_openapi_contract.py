"""契约测试：接口形状快照。

上游改名/删字段、或本服务擅自删除响应字段，都必须让这里变红（CR-4 能力 4 / TS-4）。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.bootstrap import Container
from tests.conftest import AUTH_HEADERS, PUSH_HEADERS, push_body, sample_record, seed

pytestmark = pytest.mark.contract

EXPECTED_PATHS = {
    "/api/v1/arrival/query": {"get", "post"},
    "/api/v1/arrival/export": {"get"},
    "/api/v1/arrival/all": {"get"},
    "/api/v1/records/push": {"post"},
    "/api/v1/summary": {"get"},
    "/api/v1/costs": {"get", "post"},
    "/api/v1/costs/by-product": {"get", "post"},
    "/api/v1/costs/by-sku": {"get", "post"},
    "/api/ui/summary": {"get"},
    "/api/ui/import-logs": {"get"},
    "/api/ui/push-logs": {"get"},
    "/api/ui/request-logs": {"get"},
    "/api/ui/records": {"get"},
    "/api/ui/costs": {"get"},
    "/api/ui/costs/meta": {"get"},
    "/api/ui/costs/sync": {"post"},
}

ENVELOPE_KEYS = {"code", "error_code", "message", "data", "meta"}

PUSH_DATA_KEYS = {
    "push_id",
    "duplicated",
    "source",
    "status",
    "accepted",
    "inserted",
    "updated",
    "rejected",
    "logic_version",
}

ARRIVAL_ITEM_KEYS = {
    "asin",
    "shipment_id",
    "product_name",
    "quantity",
    "channel",
    "tracking_numbers",
    "sailing_date",
    "eta_date",
    "arrival_date",
    "inspection",
    "source_file",
    "last_updated_at",
    "run_id",
}

EXPORT_ITEM_KEYS = {"ASIN", "品名", "shipment_id", "发货量", "time"}


def test_openapi_paths_snapshot(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    paths: dict[str, set[str]] = {}
    for path, operations in schema["paths"].items():
        if path.startswith("/api"):
            paths[path] = {method for method in operations if method in {"get", "post", "put", "delete"}}
    assert paths == EXPECTED_PATHS


def test_ops_endpoints_are_not_documented(client: TestClient) -> None:
    """运维端点不进 OpenAPI（探针不应暴露在调试文档里）。"""
    for path in ("/healthz", "/readyz", "/metrics"):
        assert client.get(path).status_code == 200
    schema = client.get("/openapi.json").json()
    assert not any(path in schema["paths"] for path in ("/healthz", "/readyz", "/metrics"))


def test_visual_docs_cover_all_api_paths(client: TestClient) -> None:
    """可视化文档不能落后于 OpenAPI 中已发布的业务接口。"""
    schema = client.get("/openapi.json").json()
    page = client.get("/docs").text
    api_paths = [path for path in schema["paths"] if path.startswith("/api")]
    assert [path for path in api_paths if path not in page] == []


def test_envelope_shape_is_stable(client: TestClient) -> None:
    payload = client.get("/api/v1/summary", headers=AUTH_HEADERS).json()
    assert set(payload) == ENVELOPE_KEYS
    assert payload["code"] == 0
    assert payload["error_code"] == "OK"


def test_push_response_shape_snapshot(client: TestClient) -> None:
    payload = client.post(
        "/api/v1/records/push", json=push_body(sample_record()), headers=PUSH_HEADERS
    ).json()
    assert set(payload) == ENVELOPE_KEYS
    assert set(payload["data"]) == PUSH_DATA_KEYS


def test_arrival_item_shape_snapshot(client: TestClient, container: Container) -> None:
    seed(container, count=1)
    payload = client.get("/api/v1/arrival/query?asins=B000000000", headers=AUTH_HEADERS).json()
    assert set(payload["data"]) == {"items", "total", "arrival_offset_days"}
    assert set(payload["data"]["items"][0]) == ARRIVAL_ITEM_KEYS


def test_export_item_shape_snapshot(client: TestClient, container: Container) -> None:
    seed(container, count=1)
    payload = client.get("/api/v1/arrival/export", headers=AUTH_HEADERS).json()
    assert set(payload["data"]["items"][0]) == EXPORT_ITEM_KEYS


def test_error_envelope_shape(client: TestClient) -> None:
    payload = client.get("/api/v1/summary").json()
    assert set(payload) == ENVELOPE_KEYS
    assert payload["code"] == 1
    assert payload["error_code"] == "UNAUTHORIZED"
