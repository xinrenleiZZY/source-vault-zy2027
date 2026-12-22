import pytest

from app import store
from app.knowledge_service import knowledge_service


@pytest.mark.asyncio
async def test_flow_scope_waits_for_running_flow(monkeypatch):
    async def pending():
        return [{
            "id": "kbp_flow", "safe_scope": "flow", "requested_by": "tester",
        }]

    called = False

    async def apply_publish(request_id, actor):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(knowledge_service, "pending", pending)
    monkeypatch.setattr(knowledge_service, "apply_publish", apply_publish)
    monkeypatch.setattr(store, "has_running_flow", lambda: True)
    result = await knowledge_service.attempt_pending()
    assert result == {
        "applied": False,
        "reason": "flow_running",
        "request_id": "kbp_flow",
    }
    assert called is False


@pytest.mark.asyncio
async def test_job_scope_applies_at_idle_safety_point(monkeypatch):
    async def pending():
        return [{
            "id": "kbp_job", "safe_scope": "job", "requested_by": "tester",
        }]

    async def apply_publish(request_id, actor):
        assert request_id == "kbp_job"
        return {"revision": {"version": "test-r1"}}

    monkeypatch.setattr(knowledge_service, "pending", pending)
    monkeypatch.setattr(knowledge_service, "apply_publish", apply_publish)
    monkeypatch.setattr(store, "add_log", lambda *args, **kwargs: None)
    result = await knowledge_service.attempt_pending()
    assert result["applied"] is True
    assert result["revision"]["version"] == "test-r1"
