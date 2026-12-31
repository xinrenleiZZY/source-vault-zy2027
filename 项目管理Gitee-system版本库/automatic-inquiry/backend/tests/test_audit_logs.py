"""Visitor and operation audit persistence/query regression tests."""

import hashlib
import hmac

import pytest

from app import audit, config, store


def test_visitor_audit_supports_summary_search_and_ip_deduplication(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    store.add_visitor_audits(
        username="alice",
        display_name="Alice",
        ip="10.0.0.8",
        events=[
            {
                "event_type": "page_view",
                "path": "/campaigns",
                "page_title": "任务列表",
                "target": "",
            },
            {
                "event_type": "click",
                "path": "/campaigns",
                "page_title": "任务列表",
                "target": "新建任务",
            },
        ],
    )
    store.add_visitor_audits(
        username="bob",
        display_name="Bob",
        ip="10.0.0.9",
        events=[{
            "event_type": "page_view",
            "path": "/audit",
            "page_title": "审计日志",
            "target": "",
        }],
    )

    result = store.list_visitor_audit_page(page=1, page_size=20)
    assert result["total"] == 3
    assert result["summary"] == {
        "total": 3,
        "unique_ips": 2,
        "page_views": 2,
        "clicks": 1,
        "online": 2,
    }

    deduped = store.list_visitor_audit_page(
        page=1, page_size=20, dedupe_ip=True,
    )
    assert deduped["total"] == 2
    assert {item["ip"] for item in deduped["items"]} == {"10.0.0.8", "10.0.0.9"}

    searched = store.list_visitor_audit_page(
        page=1, page_size=20, q="新建任务",
    )
    assert searched["total"] == 1
    assert searched["items"][0]["event_type"] == "click"


def test_operation_audit_page_joins_profile_and_decodes_params(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    store.touch_app_user({
        "username": "alice",
        "display_name": "Alice 管理员",
        "roles": ["admin"],
    })
    store.add_audit(
        "alice",
        "settings.update",
        {"send_mode": "draft"},
        "ok",
        "10.0.0.8",
    )
    store.add_audit(
        "bob",
        "campaign.create",
        {"name": "test"},
        "error:400",
        "10.0.0.9",
    )

    result = store.list_audit_page(page=1, page_size=20)
    assert result["total"] == 2
    assert result["summary"]["actors"] == 2
    assert result["summary"]["failed"] == 1
    alice = next(item for item in result["items"] if item["username"] == "alice")
    assert alice["display_name"] == "Alice 管理员"
    assert alice["params"] == {"send_mode": "draft"}

    searched = store.list_audit_page(
        page=1, page_size=20, q="send_mode",
    )
    assert searched["total"] == 1
    assert searched["items"][0]["action"] == "settings.update"


def test_operation_audit_filters_user_and_lists_actors(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    store.touch_app_user({
        "username": "alice",
        "display_name": "Alice 管理员",
        "roles": ["admin"],
    })
    store.add_audit("alice", "settings.update", {"send_mode": "draft"}, "ok")
    store.add_audit("alice", "settings.update", {"send_mode": "send"}, "ok")
    store.add_audit("bob", "campaign.create", {"name": "test"}, "ok")
    store.add_audit("", "api.request", {"method": "GET", "path": "/api/jobs"}, "ok")

    alice_rows = store.list_audit_page(
        page=1,
        page_size=20,
        username="alice",
    )
    anonymous_rows = store.list_audit_page(
        page=1,
        page_size=20,
        anonymous=True,
    )
    actors = store.list_audit_actors()

    assert alice_rows["total"] == 2
    assert {item["username"] for item in alice_rows["items"]} == {"alice"}
    assert anonymous_rows["total"] == 1
    assert anonymous_rows["items"][0]["username"] == ""
    assert actors["anonymous_count"] == 1
    by_name = {item["username"]: item for item in actors["items"]}
    assert by_name["alice"]["display_name"] == "Alice 管理员"
    assert by_name["alice"]["record_count"] == 2
    assert by_name["bob"]["record_count"] == 1


def test_client_ip_prefers_forwarded_header():
    from starlette.requests import Request

    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [
            (b"x-forwarded-for", b"192.168.40.22, 10.0.0.2"),
            (b"x-real-ip", b"10.0.0.9"),
        ],
        "client": ("10.0.0.1", 1234),
    })

    assert audit.client_ip(request) == "192.168.40.22"


def test_client_ip_prefers_browser_reported_address_behind_docker_nat(
    monkeypatch,
):
    from starlette.requests import Request

    monkeypatch.setattr(config, "HOST_AGENT_TOKEN", "audit-test-secret")
    signature = hmac.new(
        config.HOST_AGENT_TOKEN.encode("utf-8"),
        b"ais-client-ip:192.168.0.56",
        hashlib.sha256,
    ).hexdigest()
    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [
            (b"x-ais-client-ip", b"192.168.0.56"),
            (b"x-ais-client-ip-signature", signature.encode("ascii")),
            (b"x-forwarded-for", b"172.19.0.1"),
            (b"x-real-ip", b"172.19.0.1"),
        ],
        "client": ("127.0.0.1", 1234),
    })

    assert audit.client_ip(request) == "192.168.0.56"


@pytest.mark.asyncio
async def test_host_agent_client_ip_probe_returns_direct_peer():
    from starlette.requests import Request

    from app import host_agent

    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/client-ip",
        "headers": [],
        "client": ("192.168.0.56", 1234),
    })
    response = await host_agent.client_ip_probe(request)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert b"192.168.0.56" in response.body
    assert b'"signature":' in response.body


def test_operation_middleware_audits_all_methods_and_keeps_domain_audit(
    tmp_path, monkeypatch,
):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    app = FastAPI()
    app.add_middleware(audit.OperationAuditMiddleware)

    @app.post("/api/demo/generic")
    async def generic() -> dict:
        return {"ok": True}

    @app.post("/api/demo/manual")
    async def manual() -> dict:
        store.add_audit("alice", "demo.manual", {"id": 1}, "ok")
        return {"ok": True}

    @app.get("/api/demo/read")
    async def read() -> dict:
        return {"ok": True}

    client = TestClient(app)
    monkeypatch.setattr(config, "HOST_AGENT_TOKEN", "audit-test-secret")
    signature = hmac.new(
        config.HOST_AGENT_TOKEN.encode("utf-8"),
        b"ais-client-ip:192.168.0.56",
        hashlib.sha256,
    ).hexdigest()
    headers = {
        "x-ais-client-ip": "192.168.0.56",
        "x-ais-client-ip-signature": signature,
        "x-forwarded-for": "172.19.0.1",
    }
    assert client.post("/api/demo/generic", headers=headers).status_code == 200
    assert client.post("/api/demo/manual", headers=headers).status_code == 200
    assert client.get("/api/demo/read", headers=headers).status_code == 200

    result = store.list_audit_page(page=1, page_size=20)
    assert result["total"] == 4
    api_items = [
        item for item in result["items"] if item["action"] == "api.request"
    ]
    assert {item["params"]["method"] for item in api_items} == {"GET", "POST"}
    manual_item = next(
        item for item in result["items"] if item["action"] == "demo.manual"
    )
    assert all(item["ip"] == "192.168.0.56" for item in api_items)
    assert manual_item["ip"] == "192.168.0.56"
    assert store.list_audit_page(page=1, page_size=20, is_api=True)["total"] == 3
    assert store.list_audit_page(page=1, page_size=20, is_api=False)["total"] == 1
