"""Real DSH Bridge smoke test.

Run from ``backend``:

    python scripts/dsh_bridge_smoke.py --model-test

Credentials are read from DSH_BRIDGE_BASE_URL / DSH_BRIDGE_TOKEN and are never
printed. The synthetic test session is closed in every case.
"""

from __future__ import annotations

import argparse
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


def _print(label: str, value: object) -> None:
    print(f"\n=== {label} ===")
    print(json.dumps(value, ensure_ascii=False, indent=2))


async def run(model_test: bool) -> int:
    client = DSHBridgeClient()
    if not client.configured:
        print("DSH Bridge is not configured.")
        return 2

    session_id = ""
    revision = 0
    created = False
    try:
        health = await client.healthz()
        ready = await client.readyz()
        capabilities = await client.capabilities()
        _print("healthz", health)
        _print("readyz", ready)
        _print("capabilities", capabilities)

        now = int(time.time() * 1000)
        nonce = uuid.uuid4().hex
        session_key = f"sha256:{uuid.uuid4().hex}{uuid.uuid4().hex}"
        supplier_ref = f"supplier:sha256:{uuid.uuid4().hex}"
        created_body = {
            "schema_version": "1.0",
            "session_key": session_key,
            "session_type": "task",
            "title": "[AIS][NO1][#inquiry999] 弹弓 · 神鹰户外用品厂",
            "scope": {
                "tenant_id": "ais-smoke",
                "account_id": "no1",
                "customer_id": f"smoke-{nonce}",
                "conv_key": f"smoke:{nonce}",
                "campaign_id": 990001,
                "product_key": f"sha256:{uuid.uuid4().hex}",
                "task_started_at": now - 120_000,
            },
            "supplier_ref": supplier_ref,
            "policy": {
                "strict_evidence": True,
                "allow_cross_product_memory": False,
                "max_reply_chars": 120,
                "response_language": "zh-CN",
            },
            "ttl_seconds": 3600,
        }
        session = await client.create_session(created_body)
        session_id = str(session["session_id"])
        revision = int(session["revision"])
        created = True
        _print("session", session)

        buyer_id = f"smoke-buyer-{uuid.uuid4().hex}"
        supplier_id = f"smoke-supplier-{uuid.uuid4().hex}"
        appended = await client.append_messages(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "batch_id": f"smoke-batch-{uuid.uuid4().hex}",
                "source": {
                    "account_id": "no1",
                    "campaign_id": 990001,
                    "allowed_after": now - 120_000,
                },
                "messages": [
                    {
                        "message_id": buyer_id,
                        "role": "buyer",
                        "sender": {"id": "buyer-smoke", "name": "AIS smoke buyer"},
                        "sent_at": now - 30_000,
                        "content": {
                            "text": (
                                "您好，定制弹弓350套，到广州白云，"
                                "一套24个，请报单价、运费和大货工期。"
                            ),
                            "images": [],
                        },
                        "source": "ais-smoke",
                        "within_task_scope": True,
                    },
                    {
                        "message_id": supplier_id,
                        "role": "supplier",
                        "sender": {"id": "supplier-smoke", "name": "测试供应商"},
                        "sent_at": now - 10_000,
                        "content": {
                            "text": (
                                "这款可以定制，单价65元/套，起订量350套，"
                                "大货工期20天，到广州白云运费另计。"
                            ),
                            "images": [],
                        },
                        "source": "ais-smoke",
                        "within_task_scope": True,
                    },
                ],
            },
            idempotency_key=f"smoke-messages-{nonce}",
        )
        revision = int(appended["revision"])
        _print("messages", appended)
        if not model_test:
            return 0

        analysis = await client.analyze(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "analysis_id": f"smoke-analysis-{uuid.uuid4().hex}",
                "message_ids": [buyer_id, supplier_id],
                "task_context": {
                    "campaign_id": 990001,
                    "campaign_name": "AIS DSH smoke test",
                    "product": "定制弹弓",
                    "inquiry_text": "定制弹弓350套，到广州白云",
                    "order_quantity": "350套",
                    "delivery_location": "广州白云",
                    "task_started_at": now - 120_000,
                },
                "verified_facts": [],
                "missing_fields": [
                    "unit_price",
                    "freight",
                    "sample_fee_refundable",
                    "sample_lead_time",
                    "bulk_lead_time",
                    "defect_terms_confirmation",
                ],
                "policy": {
                    "strict_evidence": True,
                    "allow_inference": False,
                    "max_supplier_profile_updates": 3,
                },
            },
            idempotency_key=f"smoke-analysis-{nonce}",
        )
        revision = int(analysis["revision"])
        _print("analyze", analysis)

        approved_facts = [
            {
                "field": item["field"],
                "value": item["normalized_value"],
                "evidence_message_ids": item.get("evidence_message_ids", []),
            }
            for item in analysis.get("facts", [])
            if item.get("status") == "confirmed"
            and item.get("normalized_value") is not None
        ]
        reply_requirements = analysis.get("reply_requirements") or {}
        reply = await client.reply(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "reply_id": f"smoke-reply-{uuid.uuid4().hex}",
                "analysis_id": analysis["analysis_id"],
                "action": "ask",
                "approved_facts": approved_facts,
                "missing_fields": analysis.get("missing_fields", []),
                "constraints": reply_requirements,
            },
            idempotency_key=f"smoke-reply-{nonce}",
        )
        revision = int(reply["revision"])
        _print("reply", reply)
        commit = await client.commit(
            session_id,
            {
                "schema_version": "1.0",
                "expected_revision": revision,
                "commit_id": f"smoke-commit-{uuid.uuid4().hex}",
                "analysis_id": analysis["analysis_id"],
                "reply_id": reply["reply_id"],
                "business_action": "no_reply",
                "approved_memory_proposal_ids": [],
                "rejected_memory_proposals": [],
                "business_validation": {
                    "passed": True,
                    "checks": {
                        "evidence_verified": True,
                        "reply_safe": True,
                        "scope_verified": True,
                    },
                },
            },
            idempotency_key=f"smoke-commit-{nonce}",
        )
        revision = int(commit["revision"])
        _print("commit", commit)
        return 0
    except DSHBridgeError as exc:
        _print(
            "DSH error",
            {
                "status_code": exc.status_code,
                "code": exc.code,
                "message": str(exc),
                "retryable": exc.retryable,
                "request_id": exc.request_id,
                "details": exc.details,
            },
        )
        return 1
    finally:
        if created and session_id:
            try:
                closed = await client.close_session(
                    session_id,
                    {
                        "schema_version": "1.0",
                        "expected_revision": revision,
                        "reason": "ais_smoke_test_finished",
                        "keep_supplier_profile": True,
                    },
                )
                _print("close", closed)
            except DSHBridgeError as exc:
                _print(
                    "close error",
                    {
                        "status_code": exc.status_code,
                        "code": exc.code,
                        "message": str(exc),
                        "request_id": exc.request_id,
                    },
                )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model-test",
        action="store_true",
        help="Call the real DSH model for analyze/reply (may incur usage cost).",
    )
    args = parser.parse_args()
    return asyncio.run(run(args.model_test))


if __name__ == "__main__":
    raise SystemExit(main())
