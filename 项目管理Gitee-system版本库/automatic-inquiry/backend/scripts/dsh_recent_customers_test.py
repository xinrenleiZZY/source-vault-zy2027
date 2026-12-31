"""Analyze the 10 most recently active AIS customers through DSH Host.

Run inside the API container so it uses the configured PostgreSQL state:

    python scripts/dsh_recent_customers_test.py
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import config, db, store  # noqa: E402
from app.dsh_bridge import DSHBridgeError  # noqa: E402
from app.dsh_service import (  # noqa: E402
    DSHService,
    build_dsh_session_title,
)


def _hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _task_short_no(task_no: str) -> str:
    tail = str(task_no or "").rsplit("_", 1)[-1]
    return f"#{tail}" if tail else "#inquiry"


def _order_quantity(text: str) -> str:
    match = re.search(r"(\d+(?:\.\d+)?\s*(?:套|件|个|支|张|只))", str(text or ""))
    return match.group(1).replace(" ", "") if match else ""


def _recent_customers(limit: int = 10) -> list[dict[str, Any]]:
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        return [
            dict(row)
            for row in conn.execute(
                """
                SELECT tc.campaign_id,
                       tc.conv_key,
                       COALESCE(NULLIF(tc.shop_name,''), NULLIF(tc.seller_nick,''),
                                tc.conv_key) AS supplier_name,
                       tc.last_inbound_at,
                       tc.state,
                       tc.decision,
                       c.name AS task_name,
                       c.status AS task_status,
                       c.account_id,
                       c.phrase_text,
                       c.image_file,
                       c.created_at AS campaign_created_at,
                       m.task_no,
                       (SELECT MIN(ps.epoch) FROM phrase_sends ps
                         WHERE ps.campaign_id=tc.campaign_id
                           AND ps.conv_key=tc.conv_key
                           AND (ps.text_status='sent' OR ps.image_status='sent'))
                           AS first_send_at,
                       (SELECT MIN(tc2.created_at) FROM task_contacts tc2
                         WHERE tc2.campaign_id=tc.campaign_id
                           AND tc2.conv_key=tc.conv_key) AS task_contact_created_at
                  FROM task_contacts tc
                  JOIN campaigns c ON c.id=tc.campaign_id
                  LEFT JOIN ops.campaign_metadata m
                    ON m.campaign_id=tc.campaign_id
                 WHERE c.status='running'
                   AND COALESCE(tc.last_inbound_at,0)>0
                 ORDER BY tc.last_inbound_at DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        ]


def _messages_for_customer(
    customer: dict[str, Any],
    cutoff_at: int,
    limit: int = 30,
) -> list[dict[str, Any]]:
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                """
                SELECT id, direction, sender, msg_epoch, captured_at, ui_time,
                       text, image_url
                  FROM messages
                 WHERE account_id=?
                   AND conv_key=?
                   AND COALESCE(NULLIF(msg_epoch,0),captured_at) >= ?
                 ORDER BY COALESCE(NULLIF(msg_epoch,0),captured_at) ASC
                """,
                (
                    customer["account_id"],
                    customer["conv_key"],
                    int(cutoff_at),
                ),
            ).fetchall()
        ]
    return rows[-int(limit):]


def _cutoff(customer: dict[str, Any]) -> int:
    anchors = [
        int(customer.get("first_send_at") or 0),
        int(customer.get("task_contact_created_at") or 0),
    ]
    anchors = [value for value in anchors if value > 0]
    anchor = min(anchors) if anchors else int(
        customer.get("campaign_created_at") or time.time() * 1000
    )
    campaign_floor = int(customer.get("campaign_created_at") or 0)
    return max(
        campaign_floor - 120_000 if campaign_floor else 0,
        anchor - 120_000,
    )


async def run(limit: int = 10) -> int:
    service = DSHService()
    customers = _recent_customers(limit)
    results: list[dict[str, Any]] = []

    for index, customer in enumerate(customers, 1):
        campaign_id = int(customer["campaign_id"])
        conv_key = str(customer["conv_key"])
        account_id = str(customer["account_id"] or "no1")
        task_name = str(customer["task_name"] or "未命名任务")
        supplier_name = str(customer["supplier_name"] or "未知客户")
        title = build_dsh_session_title(
            account_id=account_id,
            task_short_no=_task_short_no(str(customer.get("task_no") or "")),
            task_name=task_name,
            supplier_name=supplier_name,
        )
        cutoff_at = _cutoff(customer)
        rows = _messages_for_customer(customer, cutoff_at)
        started = time.monotonic()
        result: dict[str, Any] = {
            "index": index,
            "campaign_id": campaign_id,
            "task_name": task_name,
            "supplier_name": supplier_name,
            "title": title,
            "message_count": len(rows),
            "status": "pending",
        }
        try:
            if not rows:
                raise RuntimeError("任务边界后没有可分析消息")
            product_key = "sha256:" + _hash({
                "task": task_name,
                "phrase": customer.get("phrase_text") or "",
                "image": customer.get("image_file") or "",
            })
            scope = {
                "tenant_id": "default",
                "account_id": account_id,
                "customer_id": f"ais:{account_id}:{conv_key}",
                "conv_key": conv_key,
                "campaign_id": campaign_id,
                "product_key": product_key,
                "task_started_at": cutoff_at,
            }
            supplier_ref = "supplier:sha256:" + _hash(
                f"{account_id}:{supplier_name}"
            )
            mapping = await service.ensure_session(
                campaign_id=campaign_id,
                conv_key=conv_key,
                account_id=account_id,
                scope=scope,
                supplier_ref=supplier_ref,
                title=title,
            )
            messages = []
            for row in rows:
                direction = str(row.get("direction") or "").lower()
                role = (
                    "buyer" if direction == "out"
                    else "supplier" if direction == "in"
                    else "system"
                )
                sent_at = int(
                    row.get("msg_epoch") or row.get("captured_at") or cutoff_at
                )
                images = []
                if row.get("image_url"):
                    images.append({"url": row["image_url"]})
                messages.append({
                    "message_id": f"ais:{account_id}:{conv_key}:{row['id']}",
                    "role": role,
                    "sender": {
                        "id": str(row.get("sender") or ""),
                        "name": str(row.get("sender") or ""),
                    },
                    "sent_at": sent_at,
                    "time_text": str(row.get("ui_time") or ""),
                    "content": {
                        "text": str(row.get("text") or ""),
                        "images": images,
                    },
                    "source": "1688-chat",
                    "within_task_scope": True,
                })
            await service.append_messages(
                campaign_id,
                conv_key,
                {
                    "batch_id": "recent10:" + _hash([
                        item["message_id"] for item in messages
                    ])[:32],
                    "source": {
                        "account_id": account_id,
                        "campaign_id": campaign_id,
                        "allowed_after": cutoff_at,
                    },
                    "messages": messages,
                },
                idempotency_key="recent10-messages:" + _hash(
                    [item["message_id"] for item in messages]
                )[:32],
            )
            verified_facts = [
                {
                    "field": item["field"],
                    "value": item["value"],
                    "evidence_message_ids": item.get("evidence_message_ids") or [],
                }
                for item in store.list_dsh_approved_facts(campaign_id, conv_key)
            ]
            missing_fields = [
                field for field in (
                    "unit_price",
                    "freight",
                    "sample_fee_refundable",
                    "sample_lead_time",
                    "bulk_lead_time",
                    "defect_terms_confirmation",
                )
                if field not in {item["field"] for item in verified_facts}
            ]
            analysis_id = f"ais-recent10-{uuid.uuid4().hex}"
            analysis = await service.analyze(
                campaign_id,
                conv_key,
                {
                    "analysis_id": analysis_id,
                    "message_ids": [item["message_id"] for item in messages],
                    "task_context": {
                        "campaign_id": campaign_id,
                        "campaign_name": task_name,
                        "product": task_name,
                        "inquiry_text": str(customer.get("phrase_text") or ""),
                        "order_quantity": _order_quantity(
                            str(customer.get("phrase_text") or "")
                        ),
                        "delivery_location": "广州白云",
                        "task_started_at": cutoff_at,
                    },
                    "verified_facts": verified_facts,
                    "missing_fields": missing_fields,
                    "policy": {
                        "strict_evidence": True,
                        "allow_inference": False,
                        "max_supplier_profile_updates": 3,
                    },
                },
                request_id=f"recent10-{uuid.uuid4().hex}",
            )
            confirmed = [
                item for item in analysis.get("facts", [])
                if item.get("status") == "confirmed"
            ]
            issues = analysis.get("validation_issues") or []
            result.update({
                "status": "ok" if not issues else "completed_with_issues",
                "session_id": analysis.get("session_id"),
                "revision": analysis.get("revision"),
                "analysis_id": analysis.get("analysis_id"),
                "facts_confirmed": len(confirmed),
                "fact_fields": [item["field"] for item in confirmed],
                "missing_fields": analysis.get("missing_fields") or [],
                "validation_issues": [item.get("code") for item in issues],
                "risk_flags": analysis.get("risk_flags") or [],
                "requires_human_review": bool(
                    analysis.get("requires_human_review")
                ),
                "recommended_action": analysis.get("recommended_action"),
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            })
        except (DSHBridgeError, RuntimeError, ValueError) as exc:
            result.update({
                "status": "error",
                "error": str(exc),
                "error_code": getattr(exc, "code", ""),
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            })
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)

    summary = {
        "total": len(results),
        "ok": sum(item["status"] == "ok" for item in results),
        "completed_with_issues": sum(
            item["status"] == "completed_with_issues" for item in results
        ),
        "errors": sum(item["status"] == "error" for item in results),
        "avg_elapsed_ms": (
            round(sum(item["elapsed_ms"] for item in results) / len(results))
            if results else 0
        ),
        "total_facts_confirmed": sum(
            item.get("facts_confirmed", 0) for item in results
        ),
    }
    print(json.dumps({"summary": summary}, ensure_ascii=False, indent=2))
    return 0 if summary["errors"] == 0 else 1


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    raise SystemExit(asyncio.run(run(max(1, min(count, 20)))))
