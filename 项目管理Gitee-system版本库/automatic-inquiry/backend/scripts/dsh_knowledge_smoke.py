"""Real model smoke test for DSH knowledge_context inheritance and compliance."""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.dsh_bridge import DSHBridgeClient, DSHBridgeError  # noqa: E402


async def run() -> int:
    client = DSHBridgeClient()
    session_id = ""
    revision = 0
    created = False
    try:
        now = int(time.time() * 1000)
        nonce = uuid.uuid4().hex
        session = await client.create_session({
            "schema_version": "1.0",
            "session_key": f"sha256:{uuid.uuid4().hex}{uuid.uuid4().hex}",
            "session_type": "task",
            "scope": {
                "tenant_id": "ais-knowledge-smoke",
                "account_id": "no1",
                "customer_id": f"knowledge-{nonce}",
                "conv_key": f"knowledge:{nonce}",
                "campaign_id": 990002,
                "product_key": f"sha256:{uuid.uuid4().hex}",
                "task_started_at": now - 120_000,
            },
            "supplier_ref": f"supplier:sha256:{uuid.uuid4().hex}",
            "policy": {
                "strict_evidence": True,
                "allow_cross_product_memory": False,
                "max_reply_chars": 120,
                "response_language": "zh-CN",
            },
            "ttl_seconds": 3600,
        })
        session_id = str(session["session_id"])
        revision = int(session["revision"])
        created = True

        supplier_id = f"knowledge-supplier-{nonce}"
        await client.append_messages(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "batch_id": f"knowledge-batch-{nonce}",
                "source": {
                    "account_id": "no1",
                    "campaign_id": 990002,
                    "allowed_after": now - 120_000,
                },
                "messages": [{
                    "message_id": supplier_id,
                    "role": "supplier",
                    "sender": {"id": "supplier", "name": "知识库测试供应商"},
                    "sent_at": now - 10_000,
                    "content": {
                        "text": (
                            "可以定制，单价65元/套，起订量350套，"
                            "大货工期20天，运费另计。"
                        ),
                        "images": [],
                    },
                    "source": "ais-smoke",
                    "within_task_scope": True,
                }],
            },
            idempotency_key=f"knowledge-messages-{nonce}",
        )
        revision += 1
        knowledge = {
            "kb_version": "kb-knowledge-smoke-1",
            "sop_version": "sop-knowledge-smoke-1",
            "matched_rules": [{
                "rule_id": "followup-policy",
                "type": "policy",
                "priority": 100,
                "instruction": (
                    "确认打样费及是否可退、打样工期，并确认供应商接受"
                    "5%以下次品率和20套抽检规则"
                ),
                "required_phrases": ["打样费", "次品"],
                "forbidden_claims": ["供应商已接受次品规则"],
                "allowed_paraphrase": True,
            }],
            "sop_fields": [{
                "field": "sample_fee_refundable",
                "definition": "同时记录打样费金额及大货是否可退或抵扣",
                "required": True,
            }],
        }
        analysis = await client.analyze(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "analysis_id": f"knowledge-analysis-{nonce}",
                "message_ids": [supplier_id],
                "task_context": {
                    "campaign_id": 990002,
                    "product": "定制弹弓",
                    "order_quantity": "350套",
                    "delivery_location": "广州白云",
                    "task_started_at": now - 120_000,
                },
                "knowledge_context": knowledge,
                "verified_facts": [],
                "missing_fields": [
                    "sample_fee_refundable",
                    "sample_lead_time",
                    "defect_terms_confirmation",
                ],
            },
            idempotency_key=f"knowledge-analysis-{nonce}",
        )
        revision = int(analysis["revision"])
        approved = [
            {
                "field": item["field"],
                "value": item["normalized_value"],
                "evidence_message_ids": item.get("evidence_message_ids", []),
            }
            for item in analysis.get("facts", [])
            if item.get("status") == "confirmed"
            and item.get("normalized_value") is not None
        ]
        reply = await client.reply(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "reply_id": f"knowledge-reply-{nonce}",
                "analysis_id": analysis["analysis_id"],
                "action": "ask",
                "approved_facts": approved,
                "missing_fields": analysis.get("missing_fields", []),
                "constraints": analysis.get("reply_requirements", {}),
            },
            idempotency_key=f"knowledge-reply-{nonce}",
        )
        revision = int(reply["revision"])
        report = {
            "analysis_knowledge": analysis.get("knowledge_context"),
            "reply_knowledge": reply.get("knowledge_context"),
            "reply_draft": reply.get("reply_draft"),
            "compliance": reply.get("compliance"),
            "requires_human_review": reply.get("requires_human_review"),
            "validation_issues": reply.get("validation_issues"),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        analysis_ok = (
            analysis.get("knowledge_context", {}).get("applied") is True
        )
        inherited_ok = (
            reply.get("knowledge_context", {}).get("source")
            == "inherited_analysis"
        )
        compliance = reply.get("compliance") or {}
        no_knowledge_violations = (
            not compliance.get("knowledge_forbidden_claim")
            and not compliance.get("knowledge_exact_reply_mismatch")
            and not compliance.get("knowledge_required_phrases_missing")
            and int(compliance.get("knowledge_rule_violations") or 0) == 0
        )
        return 0 if analysis_ok and inherited_ok and no_knowledge_violations else 1
    except DSHBridgeError as exc:
        print(json.dumps({
            "status_code": exc.status_code,
            "code": exc.code,
            "message": str(exc),
            "retryable": exc.retryable,
            "request_id": exc.request_id,
        }, ensure_ascii=False, indent=2))
        return 2
    finally:
        if created and session_id:
            try:
                await client.close_session(
                    session_id,
                    {
                        "schema_version": "1.0",
                        "expected_revision": revision,
                        "reason": "ais_knowledge_smoke_finished",
                        "keep_supplier_profile": True,
                    },
                )
            except DSHBridgeError:
                pass


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
