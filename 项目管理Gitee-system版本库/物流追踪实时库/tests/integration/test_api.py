"""接口集成测试：鉴权、查询、导出、推送（含 P0 静默失败回归）。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.bootstrap import Container
from app.models.entities import HistoryQuery, NormalizedRecord
from tests.conftest import AUTH_HEADERS, PUSH_HEADERS, push_body, sample_record, seed


def test_health_endpoints_do_not_leak_internals(client: TestClient) -> None:
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    ready = client.get("/readyz")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ok"
    assert "db_path" not in body
    assert "sqlite" not in str(body).lower()


def test_security_headers_present(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Run-Id"]


def test_api_docs_page_and_swagger_are_separate(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "text/html" in docs.headers["content-type"]
    assert "物流追踪实时库 API" in docs.text
    assert 'href="/swagger"' in docs.text

    swagger = client.get("/swagger")
    assert swagger.status_code == 200
    assert "Swagger UI" in swagger.text


def test_api_docs_remain_available_when_swagger_is_disabled(open_client: TestClient) -> None:
    docs = open_client.get("/docs")
    assert docs.status_code == 200
    assert open_client.get("/swagger").status_code == 404


def test_every_api_requires_token(client: TestClient) -> None:
    for path in ("/api/v1/summary", "/api/ui/summary", "/api/ui/records", "/api/ui/import-logs"):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json()["error_code"] == "UNAUTHORIZED"

    assert client.get("/api/v1/summary", headers={"X-API-Token": "wrong"}).status_code == 401
    assert client.get("/api/v1/summary", headers=AUTH_HEADERS).status_code == 200


def test_summary_reports_schema_and_logic_version(client: TestClient) -> None:
    data = client.get("/api/v1/summary", headers=AUTH_HEADERS).json()["data"]
    assert data["schema_version"] >= 2
    assert data["logic_version"].startswith("arrival=")
    assert data["arrival_offset_days"] == 14


def test_arrival_query_get_and_post(client: TestClient, container: Container) -> None:
    seed(container)
    result = client.get("/api/v1/arrival/query?asins=B000000000", headers=AUTH_HEADERS).json()
    assert result["code"] == 0
    item = result["data"]["items"][0]
    assert item["eta_date"] == "2026-09-10"
    assert item["arrival_date"] == "2026-09-24"

    posted = client.post(
        "/api/v1/arrival/query",
        json={"asins": ["b000000000", "B000000001"]},
        headers=AUTH_HEADERS,
    ).json()
    assert posted["data"]["total"] == 2


def test_arrival_query_rejects_bad_date(client: TestClient) -> None:
    response = client.get(
        "/api/v1/arrival/query?asins=B1&start_date=不是日期", headers=AUTH_HEADERS
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_INPUT"


def test_export_earliest_only(client: TestClient, container: Container) -> None:
    seed(container, count=3)
    result = client.get("/api/v1/arrival/export?earliest_only=true", headers=AUTH_HEADERS).json()
    assert result["code"] == 0
    data = result["data"]
    assert data["total"] == 3
    assert data["earliest_only"] is True
    assert data["logic_version"].startswith("arrival=")
    assert all(pair["time"] for pair in data["items"])
    assert all(set(pair) == {"ASIN", "品名", "shipment_id", "发货量", "time"} for pair in data["items"])


def test_export_preserves_same_asin_shipments(client: TestClient, container: Container) -> None:
    container.repository.upsert_records(
        [
            NormalizedRecord(
                shipment_id="FBA_A",
                asin="B01FS7W9MQ",
                product_name="测试商品 A",
                quantity="10",
                eta_date="2026-10-22",
            ),
            NormalizedRecord(
                shipment_id="FBA_B",
                asin="B01FS7W9MQ",
                product_name="测试商品 B",
                quantity="20",
                eta_date="2026-10-23",
            ),
        ],
        source_file="seed.xlsx",
        capture_at="2026-09-08T10:00:00+08:00",
        run_id="same-asin",
    )

    data = client.get("/api/v1/arrival/export", headers=AUTH_HEADERS).json()["data"]

    assert data["items"] == [
        {
            "ASIN": "B01FS7W9MQ",
            "品名": "测试商品 A",
            "shipment_id": "FBA_A",
            "发货量": "10",
            "time": "2026-11-05",
        },
        {
            "ASIN": "B01FS7W9MQ",
            "品名": "测试商品 B",
            "shipment_id": "FBA_B",
            "发货量": "20",
            "time": "2026-11-06",
        },
    ]


def test_export_writes_data_request_log(client: TestClient, container: Container) -> None:
    seed(container, count=3)
    headers = {
        **AUTH_HEADERS,
        "User-Agent": "downstream-sync/1.0",
        "X-Request-Id": "export-audit-1",
    }
    result = client.get(
        "/api/v1/arrival/export?earliest_only=true&upcoming_only=false&start_date=2026-09-20",
        headers=headers,
    ).json()
    assert result["meta"]["request_log_id"] > 0

    logs = client.get("/api/ui/request-logs", headers=AUTH_HEADERS).json()
    assert logs["code"] == 0
    assert logs["data"]["total"] == 1
    item = logs["data"]["items"][0]
    assert item["endpoint"] == "/api/v1/arrival/export"
    assert item["client_ip"] == "testclient"
    assert item["user_agent"] == "downstream-sync/1.0"
    assert item["start_date"] == "2026-09-20"
    assert item["end_date"] is None
    assert item["upcoming_only"] is False
    assert item["earliest_only"] is True
    assert item["total"] == result["data"]["total"]
    assert item["run_id"] == "export-audit-1"
    assert item["logic_version"] == result["data"]["logic_version"]
    assert item["requested_at"]

    summary = client.get("/api/v1/summary", headers=AUTH_HEADERS).json()["data"]
    assert summary["last_data_request"]["run_id"] == "export-audit-1"


def test_export_alias_also_records_actual_endpoint(client: TestClient, container: Container) -> None:
    seed(container, count=1)
    result = client.get("/api/v1/arrival/all", headers=AUTH_HEADERS)
    assert result.status_code == 200
    logs = client.get("/api/ui/request-logs", headers=AUTH_HEADERS).json()["data"]["items"]
    assert logs[0]["endpoint"] == "/api/v1/arrival/all"


def test_push_updates_and_is_idempotent(client: TestClient) -> None:
    body = push_body(sample_record())
    first = client.post("/api/v1/records/push", json=body, headers=PUSH_HEADERS)
    assert first.status_code == 200
    payload = first.json()
    assert payload["code"] == 0
    assert payload["message"] == "修改更新成功"
    assert payload["data"]["inserted"] == 1
    assert payload["data"]["status"] == "success"

    again = client.post("/api/v1/records/push", json=body, headers=PUSH_HEADERS)
    assert again.json()["data"]["duplicated"] is True
    assert again.json()["data"]["inserted"] == 0


def test_push_requires_push_token(client: TestClient) -> None:
    response = client.post("/api/v1/records/push", json=push_body(sample_record()), headers=AUTH_HEADERS)
    assert response.status_code == 401


def test_push_dry_run_does_not_write(client: TestClient, container: Container) -> None:
    before = container.repository.counts().total_records
    response = client.post(
        "/api/v1/records/push?dry_run=true",
        json=push_body(sample_record(货件单号="FBA_DRYRUN_1")),
        headers=PUSH_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "dry-run"
    assert container.repository.counts().total_records == before


def test_push_all_rejected_returns_error(client: TestClient, container: Container) -> None:
    """P0 回归：整批被拒不得再报"修改更新成功"。"""
    before = container.repository.counts().total_records
    body = push_body({"品名": "没有关键字段"}, {"品名": "也没有"}, push_id="reject-1")
    response = client.post("/api/v1/records/push", json=body, headers=PUSH_HEADERS)
    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] != 0
    assert payload["error_code"] == "ALL_RECORDS_REJECTED"
    assert len(payload["data"]["rejected"]) == 2
    assert container.repository.counts().total_records == before

    fixed = client.post(
        "/api/v1/records/push",
        json=push_body(sample_record(货件单号="FBA_FIXED_1"), push_id="reject-1"),
        headers=PUSH_HEADERS,
    )
    assert fixed.status_code == 200
    assert fixed.json()["data"]["inserted"] == 1


def test_push_unparseable_date_is_rejected(client: TestClient, container: Container) -> None:
    """P0 回归：日期解析失败必须进 rejected，而不是静默写入 NULL。"""
    response = client.post(
        "/api/v1/records/push",
        json=push_body(sample_record(货件单号="FBA_BADDATE_1", 预计到港时间="不是日期")),
        headers=PUSH_HEADERS,
    )
    assert response.status_code == 422
    rejected = response.json()["data"]["rejected"]
    assert rejected
    assert "eta_date" in rejected[0]["reason"]
    rows, total = container.repository.query_history(
        HistoryQuery(
            conditions=["shipment_id = ?"], params=["FBA_BADDATE_1"], page=1, page_size=10
        )
    )
    assert rows == []
    assert total == 0


def test_push_missing_blank_eta_is_allowed(client: TestClient, container: Container) -> None:
    """字段缺失（本来没数据）是合法的，不应被当成解析失败。"""
    response = client.post(
        "/api/v1/records/push",
        json=push_body(sample_record(货件单号="FBA_NOETA_1", 预计到港时间="")),
        headers=PUSH_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["data"]["inserted"] == 1
    rows, _ = container.repository.query_history(
        HistoryQuery(
            conditions=["shipment_id = ?"], params=["FBA_NOETA_1"], page=1, page_size=10
        )
    )
    assert rows and rows[0].eta_date is None


def test_push_validation_error_hides_body(client: TestClient) -> None:
    secret = "这段内容不应该出现在错误响应里"
    response = client.post(
        "/api/v1/records/push",
        json=push_body({"ASIN": "B1", "货件单号": "F1", "发货量": {"x": secret}}),
        headers=PUSH_HEADERS,
    )
    assert response.status_code == 422
    assert "invalid_fields" in response.text
    assert secret not in response.text


def test_ui_records_filters_and_pagination(client: TestClient, container: Container) -> None:
    seed(container, count=5)
    page = client.get("/api/ui/records?page_size=2&has_eta=true", headers=AUTH_HEADERS).json()
    assert page["code"] == 0
    assert page["data"]["page_size"] == 2
    assert len(page["data"]["items"]) <= 2
    assert page["data"]["total"] >= 5

    filtered = client.get("/api/ui/records?asin=b000000001", headers=AUTH_HEADERS).json()
    assert filtered["data"]["total"] == 1

    assert client.get("/api/ui/records?has_eta=maybe", headers=AUTH_HEADERS).status_code == 400


def test_ui_batch_logs(client: TestClient) -> None:
    logs = client.get("/api/ui/import-logs", headers=AUTH_HEADERS).json()
    assert logs["code"] == 0
    assert "items" in logs["data"]
    pushes = client.get("/api/ui/push-logs", headers=AUTH_HEADERS).json()
    assert pushes["data"]["page"] == 1
    requests = client.get("/api/ui/request-logs", headers=AUTH_HEADERS).json()
    assert requests["data"]["page"] == 1


def test_unknown_route_returns_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/not-exist", headers=AUTH_HEADERS)
    assert response.status_code == 404
    assert response.json()["code"] == 1


def test_metrics_exposes_counters(client: TestClient) -> None:
    client.get("/healthz")
    data = client.get("/metrics").json()["data"]
    assert data["counters"]["requests"] >= 1


def test_readyz_reports_auth_mode(client: TestClient) -> None:
    assert client.get("/readyz").json()["auth_mode"] == "token"


def test_open_mode_allows_tokenless_reads_and_writes(open_client: TestClient, ) -> None:
    """临时开放期间：上游不需要任何配置即可推送，网页也不需要令牌。"""
    assert open_client.get("/readyz").json()["auth_mode"] == "open"
    assert open_client.get("/api/v1/summary").status_code == 200
    assert open_client.get("/api/ui/summary").status_code == 200
    pushed = open_client.post("/api/v1/records/push", json=push_body(sample_record()))
    assert pushed.status_code == 200
    assert pushed.json()["data"]["inserted"] == 1
