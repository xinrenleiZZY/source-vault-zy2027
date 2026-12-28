"""审计 API 与小汇代理测试。"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.api.v1 import audit as audit_api
from app.config import settings


def test_xiaohui_proxy_uses_current_jwt_and_never_forwards_include_ids(monkeypatch):
    captured: dict = {}
    payload = {
        "total": 1, "page": 1, "page_size": 50, "total_pages": 1,
        "items": [{"id": 1, "source": "feishu", "tools": [{"tool": "query_profit"}]}],
    }

    class _Response:
        status_code = 200

        def json(self):
            return payload

    class _Client:
        def __init__(self, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url, params=None, headers=None):
            captured.update({"url": url, "params": params, "headers": headers})
            return _Response()

    monkeypatch.setattr(settings, "PORTAL_AUDIT_API_BASE_URL", "http://portal.test:6690")
    monkeypatch.setattr(audit_api.httpx, "AsyncClient", _Client)
    views: list[tuple] = []
    monkeypatch.setattr(
        audit_api,
        "_record_audit_view",
        lambda _request, action, description: views.append((action, description)),
    )

    app = FastAPI()
    app.include_router(audit_api.router, prefix="/api/v1/audit")
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/audit/xiaohui-usage/events",
            params={
                "days": 7,
                "source": "feishu",
                "status": "success",
                "q": "zzy",
                "tool": "query_profit",
                "replenishment": "true",
                "include_ids": "true",
                "page": 1,
                "page_size": 20,
            },
            headers={"Authorization": "Bearer current-portal-jwt"},
        )

    assert response.status_code == 200, response.text
    assert response.json() == payload
    assert captured["url"] == "http://portal.test:6690/api/analytics/xiaohui-usage/events"
    assert captured["headers"]["Authorization"] == "Bearer current-portal-jwt"
    assert captured["params"] == {
        "days": 7,
        "page": 1,
        "page_size": 20,
        "source": "feishu",
        "status": "success",
        "q": "zzy",
        "tool": "query_profit",
        "replenishment": "true",
    }
    assert "include_ids" not in captured["params"]
    assert views and views[0][0] == "xiaohui_log_read"


def test_xiaohui_proxy_maps_portal_permission_error(monkeypatch):
    class _Response:
        status_code = 403

    class _Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, *_args, **_kwargs):
            return _Response()

    monkeypatch.setattr(audit_api.httpx, "AsyncClient", _Client)
    app = FastAPI()
    app.include_router(audit_api.router, prefix="/api/v1/audit")
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/audit/xiaohui-usage/events",
            headers={"Authorization": "Bearer current-portal-jwt"},
        )
    assert response.status_code == 403
    assert "没有主系统小汇审计查看权限" in response.json()["detail"]


def test_xiaohui_proxy_filters_selected_interval_and_forwards_category(monkeypatch):
    shanghai = ZoneInfo("Asia/Shanghai")
    today = date.today()
    start_date = today - timedelta(days=3)
    end_date = today - timedelta(days=1)

    def _utc_value(day: date, hour: int, minute: int = 0) -> str:
        return (
            datetime.combine(day, time(hour, minute), tzinfo=shanghai)
            .astimezone(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    payload = {
        "total": 4,
        "page": 1,
        "page_size": 200,
        "total_pages": 1,
        "items": [
            {"id": 1, "created_at": _utc_value(start_date, 10), "tools": [{"tool": "query_profit"}]},
            {"id": 2, "created_at": _utc_value(end_date, 23), "tools": [{"tool": "query_profit"}]},
            {"id": 3, "created_at": _utc_value(today, 0), "tools": [{"tool": "query_profit"}]},
            {"id": 4, "created_at": _utc_value(start_date, 0, 30), "tools": [{"category": "profit"}]},
        ],
    }
    captured: dict = {}

    class _Response:
        status_code = 200

        def json(self):
            return payload

    class _Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url, params=None, headers=None):
            captured.update({"params": dict(params or {}), "headers": headers})
            return _Response()

    monkeypatch.setattr(audit_api.httpx, "AsyncClient", _Client)
    monkeypatch.setattr(audit_api, "_record_audit_view", lambda *_args, **_kwargs: None)

    app = FastAPI()
    app.include_router(audit_api.router, prefix="/api/v1/audit")
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/audit/xiaohui-usage/events",
            params={
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "source": "feishu",
                "category": "profit",
                "page": 2,
                "page_size": 2,
            },
            headers={"Authorization": "Bearer current-portal-jwt"},
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 3
    assert body["page"] == 2
    assert body["page_size"] == 2
    assert body["total_pages"] == 2
    assert [item["id"] for item in body["items"]] == [4]
    assert captured["params"]["days"] == 4
    assert captured["params"]["page"] == 1
    assert captured["params"]["page_size"] == 200
    assert captured["params"]["category"] == "profit"
    assert captured["params"]["source"] == "feishu"
    assert captured["headers"]["Authorization"] == "Bearer current-portal-jwt"


def test_resolve_time_range_validates_complete_and_bounded_interval():
    start_at, end_at, start_date, end_date, custom = audit_api._resolve_time_range(
        None, date(2026, 9, 1), date(2026, 9, 7),
    )
    assert custom is True
    assert start_date == date(2026, 9, 1)
    assert end_date == date(2026, 9, 7)
    assert start_at == datetime(2026, 9, 1, 0, 0)
    assert end_at == datetime(2026, 9, 8, 0, 0)

    with pytest.raises(HTTPException, match="需同时选择"):
        audit_api._resolve_time_range(None, date(2026, 9, 1), None)
    with pytest.raises(HTTPException, match="不能晚于"):
        audit_api._resolve_time_range(None, date(2026, 9, 8), date(2026, 9, 1))
    with pytest.raises(HTTPException, match="最多选择 180 天"):
        audit_api._resolve_time_range(
            None, date(2026, 1, 1), date(2026, 7, 1),
        )


def test_page_view_sanitizes_query_and_maps_app(monkeypatch):
    captured: dict = {}
    monkeypatch.setattr(
        audit_api.audit_service,
        "record_visitor_event",
        lambda _request, **kwargs: captured.update(kwargs),
    )
    scope = {
        "type": "http", "http_version": "1.1", "method": "POST", "scheme": "http",
        "path": "/api/v1/audit/page-view", "raw_path": b"/api/v1/audit/page-view",
        "query_string": b"", "root_path": "", "headers": [],
        "client": ("10.0.0.8", 10000), "server": ("testserver", 80),
        "state": {"user": {"sub": "zzy", "user_id": 7}},
    }
    request = Request(scope)
    result = asyncio.run(
        audit_api.report_page_view(
            audit_api.PageViewPayload(path="/audit?tab=operations#section"),
            request,
        )
    )
    assert result == {"ok": True}
    assert captured["path"] == "/audit"
    assert captured["event_type"] == "page_view"
    assert captured["detail"]["app_code"] == "audit"


def test_csv_safe_prevents_spreadsheet_formula_injection():
    assert audit_api._csv_safe("=cmd()") == "'=cmd()"
    assert audit_api._csv_safe("  +SUM(A1:A2)") == "'  +SUM(A1:A2)"
    assert audit_api._csv_safe("normal") == "normal"
    assert audit_api._csv_safe(123) == 123


def test_robot_and_personnel_summary_aggregation():
    events = [
        {
            "id": 1,
            "source": "feishu",
            "created_at": "2026-12-22T09:00:00+08:00",
            "status": "success",
            "duration_ms": 1200,
            "tools": [{"tool": "query_profit"}],
            "actor": {
                "name": "钟正洋", "account_matched": True,
                "portal_username": "zzy", "portal_display_name": "Zenyth",
            },
        },
        {
            "id": 2,
            "source": "web",
            "created_at": "2026-12-22T10:00:00+08:00",
            "status": "failed",
            "duration_ms": 800,
            "tools": [{"tool": "query_profit"}, {"tool": "calc_detail"}],
            "actor": {
                "name": "钟正洋", "account_matched": True,
                "portal_username": "zzy", "portal_display_name": "Zenyth",
            },
        },
        {
            "id": 3,
            "source": "feishu",
            "created_at": "2026-12-22T11:00:00+08:00",
            "status": "cancelled",
            "duration_ms": 500,
            "tools": [{"category": "profit"}],
            "actor": {"name": "外部用户", "ref": "feishu:unknown", "account_matched": False},
        },
    ]

    robot = audit_api._summarize_robot_events(events)
    assert robot["total"] == 3
    assert robot["unique_users"] == 2
    assert robot["success"] == 1
    assert robot["failed"] == 1
    assert robot["cancelled"] == 1
    assert robot["avg_duration_ms"] == 833
    assert robot["users"][0]["portal_username"] == "zzy"
    assert robot["users"][0]["calls"] == 2
    assert robot["users"][0]["avg_duration_ms"] == 1000

    personnel = audit_api._merge_personnel(
        [{"username": "zzy", "display_name": "Zenyth", "count": 8, "last_at": "2026-12-22T08:00:00"}],
        [{"username": "zzy", "display_name": "Zenyth", "count": 2, "last_at": "2026-12-22T08:30:00"}],
        robot["users"],
    )
    by_key = {row["key"]: row for row in personnel}
    assert by_key["zzy"]["visitor_count"] == 8
    assert by_key["zzy"]["operation_count"] == 2
    assert by_key["zzy"]["robot_count"] == 2
    assert by_key["zzy"]["total_count"] == 12
    assert by_key["zzy"]["last_at"] == "2026-12-22T10:00:00"
    assert any(row["username"] is None and row["robot_count"] == 1 for row in personnel)
