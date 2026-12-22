"""Visitor and operation audit persistence/query regression tests."""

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


def test_operation_middleware_fills_ip_and_skips_duplicate_manual_audit(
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

    client = TestClient(app)
    headers = {"x-forwarded-for": "192.168.40.22, 10.0.0.2"}
    assert client.post("/api/demo/generic", headers=headers).status_code == 200
    assert client.post("/api/demo/manual", headers=headers).status_code == 200

    result = store.list_audit_page(page=1, page_size=20)
    assert result["total"] == 2
    generic_item = next(
        item for item in result["items"] if item["action"] == "api.request"
    )
    manual_item = next(
        item for item in result["items"] if item["action"] == "demo.manual"
    )
    assert generic_item["ip"] == "192.168.40.22"
    assert generic_item["params"]["method"] == "POST"
    assert manual_item["ip"] == "192.168.40.22"
