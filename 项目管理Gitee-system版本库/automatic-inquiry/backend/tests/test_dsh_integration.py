"""AIS-side DSH mapping, approved facts and call audit."""

from __future__ import annotations

import httpx
import pytest

from app import config, store
from app.dsh_bridge import DSHBridgeClient
from app.dsh_service import DSHService, build_dsh_session_title


def _init(tmp_path, monkeypatch):
    path = tmp_path / "api.db"
    monkeypatch.setattr(config, "API_DB", path)
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    return path


def test_dsh_mapping_facts_and_call_audit_are_ais_owned(tmp_path, monkeypatch):
    _init(tmp_path, monkeypatch)
    mapping = store.save_dsh_session({
        "campaign_id": 25,
        "conv_key": "conv-1",
        "account_id": "no1",
        "session_key": "sha256:abc",
        "session_id": "session-1",
        "title": "[AIS][NO1][#inquiry049] 弹弓 · 神鹰户外用品厂",
        "revision": 3,
        "status": "active",
        "supplier_ref": "supplier:1",
        "kb_version": "kb-1",
        "sop_version": "sop-1",
    })
    assert mapping["session_id"] == "session-1"
    assert mapping["title"] == "[AIS][NO1][#inquiry049] 弹弓 · 神鹰户外用品厂"
    assert store.get_dsh_session(25, "conv-1")["revision"] == 3

    assert store.save_dsh_approved_facts(
        25,
        "conv-1",
        [{
            "field": "unit_price",
            "value": {"amount": 65, "currency": "CNY", "unit": "套"},
            "evidence_message_ids": ["msg-1"],
            "confidence": 0.95,
            "proposal_id": "proposal-1",
        }],
        analysis_id="analysis-1",
    ) == 1
    facts = store.list_dsh_approved_facts(25, "conv-1")
    assert facts[0]["field"] == "unit_price"
    assert facts[0]["value"]["amount"] == 65
    assert facts[0]["evidence_message_ids"] == ["msg-1"]

    store.record_dsh_call({
        "client_request_id": "req-client-1",
        "request_id": "req-dsh-1",
        "endpoint": "sessions/session-1/analyze",
        "method": "POST",
        "campaign_id": 25,
        "account_id": "no1",
        "conv_key": "conv-1",
        "session_id": "session-1",
        "analysis_id": "analysis-1",
        "kb_version": "kb-1",
        "sop_version": "sop-1",
        "matched_rule_ids": ["defect-terms"],
        "status_code": 200,
        "duration_ms": 123,
        "created_at": 1000,
        "finished_at": 1123,
    })
    calls = store.list_dsh_calls(campaign_id=25)
    assert calls[0]["request_id"] == "req-dsh-1"
    assert calls[0]["matched_rule_ids"] == ["defect-terms"]
    assert calls[0]["duration_ms"] == 123


@pytest.mark.asyncio
async def test_dsh_client_audits_recovery_and_knowledge_versions(
    tmp_path, monkeypatch
):
    _init(tmp_path, monkeypatch)

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "schema_version": "1.0",
            "request_id": "req-dsh-recovered",
            "session_id": "session-1",
            "revision": 4,
            "analysis_id": "analysis-1",
            "status": "completed",
            "knowledge_context": {
                "applied": True,
                "source": "request",
                "kb_version": "kb-2",
                "sop_version": "sop-2",
                "matched_rule_ids": ["defect-terms"],
            },
            "recovery": {
                "recovered": True,
                "reason_code": "DSH_SESSION_CORRUPT",
                "action": "recreated_agent_session",
                "requires_message_redelivery": False,
            },
        })

    client = DSHBridgeClient(
        "http://dsh.test/api/v1/dsh",
        "secret-token-not-for-audit",
        transport=httpx.MockTransport(handler),
        trace={
            "campaign_id": 25,
            "account_id": "no1",
            "conv_key": "conv-1",
            "session_id": "session-1",
        },
    )
    response = await client.analyze(
        "session-1",
        {
            "schema_version": "1.0",
            "expected_revision": 3,
            "analysis_id": "analysis-1",
            "knowledge_context": {
                "kb_version": "kb-2",
                "sop_version": "sop-2",
                "matched_rules": [{"rule_id": "defect-terms"}],
            },
        },
        request_id="req-client-2",
    )
    assert response["recovery"]["recovered"] is True
    calls = store.list_dsh_calls(campaign_id=25)
    assert len(calls) == 1
    call = calls[0]
    assert call["client_request_id"] == "req-client-2"
    assert call["request_id"] == "req-dsh-recovered"
    assert call["kb_version"] == "kb-2"
    assert call["sop_version"] == "sop-2"
    assert call["matched_rule_ids"] == ["defect-terms"]
    assert call["recovery_recovered"] == 1
    assert call["recovery_code"] == "DSH_SESSION_CORRUPT"
    assert "secret-token-not-for-audit" not in str(call)


class _FakeDSHClient:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    async def create_session(self, body):
        self.calls.append(("create", body))
        return {
            "session_id": "session-1",
            "revision": 1,
            "status": "active",
            "session_key": body["session_key"],
        }

    async def append_messages(self, session_id, body, **kwargs):
        self.calls.append(("messages", body))
        return {"session_id": session_id, "revision": 2}

    async def analyze(self, session_id, body, **kwargs):
        self.calls.append(("analyze", body))
        return {
            "session_id": session_id,
            "revision": 3,
            "status": "completed",
            "analysis_id": body["analysis_id"],
            "knowledge_context": {
                "kb_version": "kb-3",
                "sop_version": "sop-3",
                "matched_rule_ids": ["r-1"],
            },
            "recovery": {
                "recovered": True,
                "reason_code": "DSH_SESSION_CORRUPT",
                "requires_message_redelivery": False,
            },
        }

    async def reply(self, session_id, body, **kwargs):
        self.calls.append(("reply", body))
        return {
            "session_id": session_id,
            "revision": 4,
            "reply_id": body["reply_id"],
            "knowledge_context": {
                "source": "inherited_analysis",
                "kb_version": "kb-3",
                "sop_version": "sop-3",
            },
        }

    async def commit(self, session_id, body, **kwargs):
        self.calls.append(("commit", body))
        return {"session_id": session_id, "revision": 5, "status": "committed"}


@pytest.mark.asyncio
async def test_dsh_service_keeps_mapping_revision_and_approved_facts(
    tmp_path, monkeypatch
):
    _init(tmp_path, monkeypatch)
    fake = _FakeDSHClient()
    service = DSHService(client=fake)
    scope = {
        "tenant_id": "default",
        "account_id": "no1",
        "customer_id": "customer-1",
        "conv_key": "conv-1",
        "campaign_id": 25,
        "product_key": "product-1",
        "task_started_at": 1000,
    }
    mapping = await service.ensure_session(
        campaign_id=25,
        conv_key="conv-1",
        account_id="no1",
        scope=scope,
        supplier_ref="supplier-1",
        title=build_dsh_session_title(
            account_id="no1",
            task_short_no="#inquiry049",
            task_name="弹弓",
            supplier_name="神鹰户外用品厂",
        ),
    )
    assert mapping["revision"] == 1
    assert mapping["title"] == "[AIS][NO1][#inquiry049] 弹弓 · 神鹰户外用品厂"
    await service.append_messages(25, "conv-1", {"expected_revision": 999})
    assert fake.calls[-1][1]["expected_revision"] == 1
    analyzed = await service.analyze(
        25,
        "conv-1",
        {
            "analysis_id": "analysis-1",
            "knowledge_context": {
                "kb_version": "kb-3",
                "sop_version": "sop-3",
                "matched_rules": [{"rule_id": "r-1"}],
            },
        },
    )
    assert analyzed["recovery"]["recovered"] is True
    mapping = store.get_dsh_session(25, "conv-1")
    assert mapping["revision"] == 3
    assert mapping["status"] == "active"
    assert mapping["recovery_count"] == 1
    assert mapping["kb_version"] == "kb-3"

    await service.reply(25, "conv-1", {
        "reply_id": "reply-1",
        "analysis_id": "analysis-1",
        "action": "ask",
        "approved_facts": [],
    })
    await service.commit(
        25,
        "conv-1",
        {
            "commit_id": "commit-1",
            "analysis_id": "analysis-1",
            "reply_id": "reply-1",
            "business_action": "sent",
        },
        approved_facts=[{
            "field": "unit_price",
            "value": {"amount": 65, "currency": "CNY", "unit": "套"},
            "evidence_message_ids": ["msg-1"],
            "confidence": 0.95,
            "proposal_id": "proposal-1",
        }],
    )
    assert store.get_dsh_session(25, "conv-1")["revision"] == 5
    assert store.list_dsh_approved_facts(25, "conv-1")[0]["field"] == "unit_price"
