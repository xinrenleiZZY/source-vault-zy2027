"""Contract tests for the DSH Host bridge client."""

import json

import httpx
import pytest

from app.dsh_bridge import DSHBridgeClient, DSHBridgeError


@pytest.mark.asyncio
async def test_dsh_health_does_not_send_token_and_ready_does():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/healthz"):
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(200, json={"status": "ready"})

    client = DSHBridgeClient(
        "http://dsh.test/api/v1/dsh",
        "test-secret-token",
        transport=httpx.MockTransport(handler),
        audit=False,
    )
    assert (await client.healthz())["status"] == "ok"
    assert (await client.readyz())["status"] == "ready"

    assert "authorization" not in {
        key.lower() for key in seen[0].headers
    }
    assert seen[1].headers["authorization"] == "Bearer test-secret-token"
    assert seen[1].headers["x-ais-client"] == "automatic-inquiry-system"


@pytest.mark.asyncio
async def test_dsh_analyze_path_revision_and_idempotency():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content)
        captured["idempotency"] = request.headers.get("x-idempotency-key")
        return httpx.Response(200, json={
            "schema_version": "1.0",
            "session_id": "session-1",
            "revision": 3,
            "analysis_id": "analysis-1",
            "status": "completed",
        })

    client = DSHBridgeClient(
        "http://dsh.test/api/v1/dsh/",
        "token",
        transport=httpx.MockTransport(handler),
        audit=False,
    )
    response = await client.analyze(
        "session-1",
        {
            "schema_version": "1.0",
            "expected_revision": 2,
            "analysis_id": "analysis-1",
        },
        idempotency_key="analysis-1",
    )

    assert response["status"] == "completed"
    assert captured["path"] == "/api/v1/dsh/sessions/session-1/analyze"
    assert captured["body"]["expected_revision"] == 2
    assert captured["idempotency"] == "analysis-1"


@pytest.mark.asyncio
async def test_dsh_error_is_structured_without_token_leak():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={
            "request_id": "req-1",
            "error": {
                "code": "MODEL_UNAVAILABLE",
                "message": "model unavailable",
                "retryable": True,
                "details": {"stage": "stage1"},
            },
        })

    client = DSHBridgeClient(
        "http://dsh.test/api/v1/dsh",
        "very-secret-token",
        transport=httpx.MockTransport(handler),
        audit=False,
    )
    with pytest.raises(DSHBridgeError) as caught:
        await client.readyz()

    error = caught.value
    assert error.status_code == 503
    assert error.code == "MODEL_UNAVAILABLE"
    assert error.retryable is True
    assert error.request_id == "req-1"
    assert error.details == {"stage": "stage1"}
    assert "very-secret-token" not in str(error)
