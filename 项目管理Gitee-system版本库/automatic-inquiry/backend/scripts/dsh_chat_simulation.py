"""Simulate the next reply round for 10 recent customers without sending.

Only AIS PostgreSQL and DSH Host HTTP APIs are called. No browser, queue
worker, chat sender or real supplier message is used.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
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
from app.dsh_service import DSHService, build_dsh_session_title  # noqa: E402


def _sessions(limit: int = 10) -> list[dict[str, Any]]:
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        return [
            dict(row)
            for row in conn.execute(
                """
                WITH task_customers AS (
                  SELECT tc.campaign_id, tc.conv_key,
                       COALESCE(NULLIF(c.account_id,''), 'no1') AS account_id,
                       c.name AS task_name, c.phrase_text,
                       c.image_file, c.created_at AS campaign_created_at,
                       COALESCE(NULLIF(tc.shop_name,''), NULLIF(tc.seller_nick,''),
                                tc.conv_key) AS supplier_name,
                       m.task_no,
                       tc.state, tc.decision,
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
                  WHERE tc.campaign_id=25
                ), latest AS (
                  SELECT DISTINCT ON (tc.conv_key)
                         tc.conv_key,
                         COALESCE(m.msg_epoch,m.captured_at) AS latest_inbound_at
                    FROM task_customers tc
                    JOIN messages m
                      ON m.account_id=tc.account_id
                     AND m.conv_key=tc.conv_key
                     AND m.direction='in'
                   ORDER BY tc.conv_key,
                            COALESCE(m.msg_epoch,m.captured_at) DESC
                )
                SELECT tc.campaign_id, tc.conv_key, tc.account_id,
                       ds.session_key, ds.session_id, ds.title,
                       ds.revision, ds.supplier_ref,
                       tc.task_name, tc.phrase_text, tc.image_file,
                       tc.campaign_created_at, tc.supplier_name, tc.task_no,
                       tc.state, tc.decision, tc.first_send_at,
                       tc.task_contact_created_at, latest.latest_inbound_at
                  FROM latest
                  JOIN task_customers tc ON tc.conv_key=latest.conv_key
                  LEFT JOIN ops.dsh_sessions ds
                    ON ds.campaign_id=tc.campaign_id AND ds.conv_key=tc.conv_key
                 ORDER BY latest.latest_inbound_at DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        ]


def _cutoff(item: dict[str, Any]) -> int:
    anchors = [
        int(item.get("first_send_at") or 0),
        int(item.get("task_contact_created_at") or 0),
    ]
    anchors = [value for value in anchors if value > 0]
    anchor = min(anchors) if anchors else int(
        item.get("campaign_created_at") or time.time() * 1000
    )
    campaign_created = int(item.get("campaign_created_at") or 0)
    return max(
        campaign_created - 120_000 if campaign_created else 0,
        anchor - 120_000,
    )


def _product_key(item: dict[str, Any]) -> str:
    value = json.dumps({
        "task": item.get("task_name") or "",
        "phrase": item.get("phrase_text") or "",
        "image": item.get("image_file") or "",
    }, ensure_ascii=False, sort_keys=True)
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def _supplier_ref(item: dict[str, Any]) -> str:
    value = f"{item.get('account_id') or 'no1'}:{item.get('supplier_name') or ''}"
    return "supplier:sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def _messages(item: dict[str, Any], cutoff: int) -> list[dict[str, Any]]:
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        return [
            dict(row)
            for row in conn.execute(
                """
                SELECT id, direction, sender, msg_epoch, captured_at, ui_time,
                       text, image_url
                  FROM messages
                 WHERE account_id=? AND conv_key=?
                   AND COALESCE(NULLIF(msg_epoch,0),captured_at) >= ?
                 ORDER BY COALESCE(NULLIF(msg_epoch,0),captured_at) ASC
                """,
                (item["account_id"], item["conv_key"], int(cutoff)),
            ).fetchall()
        ]


def _display_value(field: str, value: Any) -> str:
    if field == "availability" and isinstance(value, dict):
        if value.get("available") is True:
            return "可以承接"
        if value.get("available") is False:
            return "不能承接"
    if field == "unit_price" and isinstance(value, dict) and value.get("amount"):
        unit = value.get("per") or value.get("unit") or ""
        return f"¥{value['amount']}{unit}"
    if isinstance(value, dict) and "value" in value and "unit" in value:
        return f"{value['value']}{value['unit']}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _format_message(row: dict[str, Any]) -> str:
    mine = str(row.get("direction") or "").lower() == "out"
    speaker = "我方" if mine else "供应商"
    text = str(row.get("text") or "").strip()
    if row.get("image_url"):
        text = f"{text} [图片]".strip()
    text = " ".join(text.split())
    if len(text) > 260:
        text = text[:257] + "…"
    return f"- **{speaker}** `{row.get('ui_time') or '-'}`：{text or '（空消息）'}"


async def run(limit: int, output_path: Path) -> int:
    service = DSHService()
    sessions = _sessions(limit)
    if not sessions:
        raise RuntimeError("没有找到可模拟的 DSH 任务会话")

    lines = [
        "# DSH 客户聊天模拟报告",
        "",
        "> 本报告只调用 DSH 分析和草稿接口，不调用浏览器、队列或真实发送接口。",
        "",
        "任务：`弹弓` / `A112_NO1_20261230_inquiry028`",
        "",
    ]
    summary: list[dict[str, Any]] = []

    for index, item in enumerate(sessions, 1):
        campaign_id = int(item["campaign_id"])
        conv_key = str(item["conv_key"])
        cutoff = _cutoff(item)
        messages = _messages(item, cutoff)
        task_short = str(item.get("task_no") or "").rsplit("_", 1)[-1]
        task_short = f"#{task_short}" if task_short else "#inquiry"
        title = build_dsh_session_title(
            account_id=str(item.get("account_id") or "no1"),
            task_short_no=task_short,
            task_name=str(item.get("task_name") or "未命名任务"),
            supplier_name=str(item.get("supplier_name") or "未知客户"),
        )
        message_ids = [
            f"ais:{item['account_id']}:{conv_key}:{row['id']}"
            for row in messages
        ]
        started = time.monotonic()
        error = ""
        action = "no_reply"
        draft = ""
        review = True
        decision = "模拟失败"
        facts: list[dict[str, Any]] = []
        analysis: dict[str, Any] = {}
        reply: dict[str, Any] = {}
        try:
            await service.ensure_session(
                campaign_id=campaign_id,
                conv_key=conv_key,
                account_id=str(item.get("account_id") or "no1"),
                scope={
                    "tenant_id": "default",
                    "account_id": str(item.get("account_id") or "no1"),
                    "customer_id": f"ais:{item.get('account_id') or 'no1'}:{conv_key}",
                    "conv_key": conv_key,
                    "campaign_id": campaign_id,
                    "product_key": _product_key(item),
                    "task_started_at": cutoff,
                },
                supplier_ref=_supplier_ref(item),
                title=title,
            )
            dsh_messages = []
            for row in messages:
                direction = str(row.get("direction") or "").lower()
                role = (
                    "buyer" if direction == "out"
                    else "supplier" if direction == "in"
                    else "system"
                )
                image_url = str(row.get("image_url") or "")
                dsh_messages.append({
                    "message_id": f"ais:{item['account_id']}:{conv_key}:{row['id']}",
                    "role": role,
                    "sender": {
                        "id": str(row.get("sender") or ""),
                        "name": str(row.get("sender") or ""),
                    },
                    "sent_at": int(
                        row.get("msg_epoch") or row.get("captured_at") or cutoff
                    ),
                    "time_text": str(row.get("ui_time") or ""),
                    "content": {
                        "text": str(row.get("text") or ""),
                        "images": [{"url": image_url}] if image_url else [],
                    },
                    "source": "1688-chat",
                    "within_task_scope": True,
                })
            batch_hash = hashlib.sha256(
                json.dumps(
                    [msg["message_id"] for msg in dsh_messages],
                    ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()
            await service.append_messages(
                campaign_id,
                conv_key,
                {
                    "batch_id": f"sim-messages-{batch_hash[:16]}-{uuid.uuid4().hex[:12]}",
                    "source": {
                        "account_id": item["account_id"],
                        "campaign_id": campaign_id,
                        "allowed_after": cutoff,
                    },
                    "messages": dsh_messages,
                },
                request_id=f"sim-messages-{uuid.uuid4().hex}",
            )
            missing_fields = [
                "unit_price",
                "freight",
                "sample_fee_refundable",
                "sample_lead_time",
                "bulk_lead_time",
                "defect_terms_confirmation",
            ]
            analysis = await service.analyze(
                campaign_id,
                conv_key,
                {
                    "analysis_id": f"sim-analysis-{uuid.uuid4().hex}",
                    "message_ids": message_ids,
                    "task_context": {
                        "campaign_id": campaign_id,
                        "campaign_name": item["task_name"],
                        "product": item["task_name"],
                        "inquiry_text": str(item.get("phrase_text") or ""),
                        "order_quantity": "350套",
                        "delivery_location": "广州白云",
                        "task_started_at": cutoff,
                    },
                    "verified_facts": [],
                    "missing_fields": missing_fields,
                    "policy": {
                        "strict_evidence": True,
                        "allow_inference": False,
                        "max_supplier_profile_updates": 3,
                    },
                },
                request_id=f"sim-analyze-{uuid.uuid4().hex}",
            )
            facts = [
                fact for fact in analysis.get("facts", [])
                if fact.get("status") == "confirmed"
            ]
            action = str(analysis.get("recommended_action") or "ask")
            approved_facts = [
                {
                    "field": fact["field"],
                    "value": fact["normalized_value"],
                    "evidence_message_ids": fact.get("evidence_message_ids") or [],
                }
                for fact in facts
                if fact.get("normalized_value") is not None
            ]
            reply = await service.reply(
                campaign_id,
                conv_key,
                {
                    "reply_id": f"sim-reply-{uuid.uuid4().hex}",
                    "analysis_id": analysis["analysis_id"],
                    "action": action,
                    "approved_facts": approved_facts,
                    "missing_fields": analysis.get("missing_fields") or [],
                    "constraints": analysis.get("reply_requirements") or {},
                },
                request_id=f"sim-reply-{uuid.uuid4().hex}",
            )
            draft = str(reply.get("reply_draft") or "")
            review = bool(
                analysis.get("requires_human_review")
                or reply.get("requires_human_review")
            )
            compliance_violations = (
                (reply.get("compliance") or {}).get("knowledge_rule_violations", 0)
            )
            if action in {"drop", "handoff"} and not draft:
                decision = "建议转人工/终止，本轮不生成客户消息"
            elif review or compliance_violations:
                decision = "需人工复核，本轮不自动发送"
            else:
                decision = "可模拟发送（仅草稿，未发送）"
            await service.commit(
                campaign_id,
                conv_key,
                {
                    "commit_id": f"sim-commit-{uuid.uuid4().hex}",
                    "analysis_id": analysis["analysis_id"],
                    "reply_id": reply["reply_id"],
                    "business_action": "drafted" if draft else "no_reply",
                    "approved_memory_proposal_ids": [],
                    "rejected_memory_proposals": [],
                    "business_validation": {
                        "passed": not review and not compliance_violations,
                        "checks": {
                            "evidence_verified": not bool(
                                analysis.get("validation_issues")
                            ),
                            "reply_safe": not review,
                            "scope_verified": True,
                        },
                    },
                },
                request_id=f"sim-commit-{uuid.uuid4().hex}",
            )
        except (DSHBridgeError, ValueError) as exc:
            error = str(exc)
            decision = "模拟失败"

        elapsed_ms = int((time.monotonic() - started) * 1000)
        summary.append({
            "index": index,
            "title": title,
            "status": "error" if error else "ok",
            "action": action,
            "draft_generated": bool(draft),
            "decision": decision,
            "elapsed_ms": elapsed_ms,
            "error": error,
        })
        print(json.dumps(summary[-1], ensure_ascii=False), flush=True)

        lines.extend([
            f"## {index}. {item['supplier_name']}",
            "",
            f"会话标题：`{title}`",
            "",
            "### 当前实际对话",
            "",
            *[_format_message(row) for row in messages],
            "",
            "### AI 解析",
            "",
        ])
        if error:
            lines.extend([f"模拟错误：`{error}`", ""])
            continue
        lines.append(
            f"- 意图：`{(analysis.get('classification') or {}).get('supplier_intent') or '-'}`"
        )
        lines.append(f"- 建议动作：`{action}`")
        if facts:
            display = "；".join(
                f"`{fact['field']}`={_display_value(fact['field'], fact.get('normalized_value'))}"
                for fact in facts
            )
            lines.append(f"- 已确认字段：{display}")
        else:
            lines.append("- 已确认字段：无")
        lines.append(
            "- 仍缺失："
            + ("、".join(analysis.get("missing_fields") or []) or "无")
        )
        risks = analysis.get("risk_flags") or []
        if risks:
            lines.append("- 风险提示：" + "；".join(str(risk) for risk in risks))
        issues = analysis.get("validation_issues") or []
        lines.append(
            "- 校验问题："
            + ("、".join(str(issue.get("code")) for issue in issues) or "无")
        )
        lines.append(f"- 是否人工复核：`{str(review).lower()}`")
        lines.extend([
            "",
            "### 下一轮建议回复",
            "",
            f"> {draft}" if draft else "> （本轮不建议生成客户消息）",
            "",
            f"**执行结论：{decision}**",
            "",
        ])

    lines.extend([
        "## 模拟汇总",
        "",
        "```json",
        json.dumps(summary, ensure_ascii=False, indent=2),
        "```",
        "",
    ])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "report": str(output_path),
        "total": len(summary),
        "ok": sum(item["status"] == "ok" for item in summary),
        "draft_generated": sum(item["draft_generated"] for item in summary),
        "errors": sum(item["status"] == "error" for item in summary),
    }, ensure_ascii=False))
    return 0 if all(item["status"] == "ok" for item in summary) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--output",
        default="/app/data/exports/dsh_chat_simulation.md",
    )
    args = parser.parse_args()
    return asyncio.run(run(max(1, min(args.limit, 20)), Path(args.output)))


if __name__ == "__main__":
    raise SystemExit(main())
