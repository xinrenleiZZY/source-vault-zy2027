"""审计采集服务测试：不连接数据库，验证路由映射、动作识别与任务回写。"""

from __future__ import annotations

import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.services import audit_service


def _request(
    path: str,
    *,
    method: str = "POST",
    query: str = "",
    user: dict | None = None,
    client_ip: str = "10.20.30.40",
    user_agent: str = "pytest-agent/1.0",
) -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query.encode("utf-8"),
        "root_path": "",
        "headers": [(b"user-agent", user_agent.encode("utf-8"))],
        "client": (client_ip, 54321),
        "server": ("testserver", 80),
        "state": {},
    }
    request = Request(scope)
    request.state.request_id = "req-test"
    if user is not None:
        request.state.user = user
    return request


def _user(username: str = "zzy", *, token_type: str = "user") -> dict:
    return {
        "sub": username,
        "user_id": 7,
        "display_name": "Zenyth",
        "token_type": token_type,
        "jti": "session-1",
    }


def test_bot_and_service_accounts_are_not_written_to_visitor_audit(monkeypatch):
    captured: list[dict] = []
    monkeypatch.setattr(audit_service, "_put", captured.append)

    audit_service.record_visitor_event(
        _request("/api/v1/calculation/results", method="GET", user=_user("xiaohui-bot")),
        status_code=200,
    )
    audit_service.record_visitor_event(
        _request(
            "/api/v1/calculation/results",
            method="GET",
            user=_user("report-bot", token_type="service"),
        ),
        status_code=200,
    )

    assert captured == []


def test_noisy_polling_is_aggregated_by_minute(monkeypatch):
    captured: list[dict] = []
    monkeypatch.setattr(audit_service, "_put", captured.append)

    audit_service.record_visitor_event(
        _request(
            "/api/v1/notifications",
            method="GET",
            user=_user(),
            client_ip="192.168.40.55",
            user_agent="Chrome/130",
        ),
        status_code=200,
        duration_ms=42,
    )

    assert captured and captured[0]["kind"] == "minute"
    payload = captured[0]["payload"]
    assert payload["username"] == "zzy"
    assert payload["path"] == "/api/v1/notifications"
    assert payload["duration_ms"] == 42


def test_visitor_app_mapping_distinguishes_pages_and_api():
    assert audit_service.app_for_path("/calculation/B012345678") == (
        "calculation_detail", "计算结果详情",
    )
    assert audit_service.app_for_path("/advance-add/manage") == (
        "advance_add_manage", "提前加订管理",
    )
    assert audit_service.app_for_path("/audit") == ("audit", "审计日志")
    assert audit_service.app_for_path("/api/v1/calculation/analyze/B012345678") == (
        "api", "系统接口",
    )


def test_operation_descriptions_cover_analysis_and_plan_jobs():
    analyze = audit_service.describe_operation(
        _request("/api/v1/calculation/analyze/B0TEST0001"),
        200,
        job_id="job-analyze",
    )
    assert analyze["module_code"] == "calculation"
    assert analyze["action_code"] == "analyze_asin"
    assert analyze["resource_id"] == "B0TEST0001"
    assert analyze["job_id"] == "job-analyze"
    assert analyze["result"] == "submitted"

    sync_analyze = audit_service.describe_operation(
        _request("/api/v1/calculation/trigger/B0TEST0001"),
        200,
        job_id="job-sync",
    )
    assert sync_analyze["action_code"] == "sync_analyze_asin"
    assert sync_analyze["description"].startswith("同步外部数据并分析")

    plan = audit_service.describe_operation(
        _request("/api/v1/plans/12/tasks"),
        200,
        job_id="job-plan",
    )
    assert plan["module_code"] == "plans"
    assert plan["action_code"] == "run_plan"
    assert plan["resource_id"] == "12"
    assert plan["result"] == "submitted"


def test_operation_results_and_readonly_post_filtering():
    failed = audit_service.describe_operation(
        _request("/api/v1/calculation/analyze/B0TEST0001"),
        500,
    )
    assert failed["result"] == "failed"

    denied = audit_service.describe_operation(
        _request("/api/v1/plans/12/tasks"),
        403,
    )
    assert denied["result"] == "denied"

    assert audit_service.describe_operation(
        _request("/api/v1/analysis/period-profit"),
        200,
    ) is None
    assert audit_service.describe_operation(
        _request("/api/v1/plans/asin-candidates"),
        200,
    ) is None


def test_bind_job_and_actor_metadata_are_kept_on_request():
    request = _request("/api/v1/calculation/analyze/B0TEST0001", user=_user())
    audit_service.bind_job_to_request(request, "abc123")

    assert request.state.audit_job_id == "abc123"
    actor = audit_service.actor_from_request(request)
    assert actor["username"] == "zzy"
    assert actor["actor_type"] == "user"
    assert actor["channel"] == "web"
    assert actor["session_ref"] and len(actor["session_ref"]) == 16


def test_request_state_job_binding_survives_base_http_middleware():
    test_app = FastAPI()
    observed: list[str | None] = []

    @test_app.middleware("http")
    async def audit_like_middleware(request, call_next):
        response = await call_next(request)
        observed.append(getattr(request.state, "audit_job_id", None))
        return response

    @test_app.post("/bind")
    async def bind(request: Request):
        audit_service.bind_job_to_request(request, "job-middleware")
        return {"job_id": "job-middleware"}

    with TestClient(test_app) as client:
        response = client.post("/bind")

    assert response.status_code == 200
    assert observed == ["job-middleware"]


def test_login_event_is_always_recorded_with_web_channel(monkeypatch):
    captured: list[dict] = []
    monkeypatch.setattr(audit_service, "_put", captured.append)

    request = _request("/api/auth/sso/callback", method="GET", user=_user())
    audit_service.record_login_event(request, _user(), event_type="login")

    assert len(captured) == 1
    assert captured[0]["event_type"] == "login"
    assert captured[0]["path"] == "/auth/login"
    assert captured[0]["channel"] == "web"
    assert captured[0]["result"] == "success"


class _UpdateResult:
    def __init__(self, rowcount: int):
        self.rowcount = rowcount


class _FakeSession:
    def __init__(self):
        self.calls = 0
        self.commits = 0

    async def execute(self, _statement):
        self.calls += 1
        return _UpdateResult(0 if self.calls == 1 else 1)

    async def commit(self):
        self.commits += 1

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None


def test_terminal_job_result_retries_until_operation_log_exists(monkeypatch):
    session = _FakeSession()
    monkeypatch.setattr(audit_service, "async_session_factory", lambda: session)

    async def _fast_sleep(_seconds):
        return None

    monkeypatch.setattr(audit_service.asyncio, "sleep", _fast_sleep)
    asyncio.run(audit_service.update_operation_for_job("job-1", "done"))

    assert session.calls == 2
    assert session.commits == 2
