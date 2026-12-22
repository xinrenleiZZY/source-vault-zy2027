"""知识库 CRUD、试运行、安全发布与版本管理。"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import repo, store
from ..bridge import BridgeError, bridge
from ..knowledge_service import knowledge_service
from ..queue import queue
from ..security import get_current_user, require_admin, require_admin_or_gm

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


class RuleBody(BaseModel):
    model_config = {"extra": "allow"}

    id: str
    kind: str
    intent: str = ""
    match_any: list[str] = Field(default_factory=list)
    action: str
    risk_level: str = "low"
    required_slots: list[str] = Field(default_factory=list)
    template: str = ""
    reason: str = ""
    max_auto_replies: int | None = None
    on_missing: str = ""
    on_repeat: str = ""
    exact_template_only: bool = False
    priority: int = 100
    sort_order: int = 100
    expected_revision: int | None = None


class ArchiveBody(BaseModel):
    reason: str = ""
    expected_revision: int | None = None


class SectionBody(BaseModel):
    value: Any = None
    sort_order: int = 100
    expected_revision: int | None = None


class PublishBody(BaseModel):
    safe_scope: str = Field(pattern="^(job|flow)$")
    note: str = ""


class PreviewBody(BaseModel):
    text: str
    slots: dict[str, Any] = Field(default_factory=dict)
    repeat_count: int = Field(0, ge=0, le=100)


def _knowledge_hits() -> dict:
    counts: dict[str, int] = {}
    recent: list[dict] = []
    if not repo.config.IM_DB.exists():
        return {"counts": counts, "recent": recent, "total": 0}
    try:
        with repo.connect_im() as conn:
            rows = conn.execute(
                "SELECT epoch,conv_name,inbound_text,ai_action,ai_reply,detail "
                "FROM auto_replies WHERE detail LIKE '%\"kb_rule_id\":\"%' "
                "ORDER BY epoch DESC LIMIT 500"
            ).fetchall()
        for row in rows:
            try:
                detail = json.loads(row["detail"] or "{}")
            except (TypeError, json.JSONDecodeError):
                continue
            rule_id = str(detail.get("kb_rule_id") or "")
            if not rule_id:
                continue
            counts[rule_id] = counts.get(rule_id, 0) + 1
            if len(recent) < 20:
                recent.append({
                    "epoch": row["epoch"],
                    "shop": row["conv_name"] or "",
                    "inbound": row["inbound_text"] or "",
                    "action": detail.get("kb_action") or row["ai_action"] or "",
                    "risk": detail.get("kb_risk") or "",
                    "rule_id": rule_id,
                    "kb_version": detail.get("kb_version") or "",
                    "sop_version": detail.get("sop_version") or "",
                    "reply": row["ai_reply"] or "",
                })
    except Exception:  # noqa: BLE001 - 命中统计失败不影响定义查看
        pass
    return {"counts": counts, "recent": recent, "total": sum(counts.values())}


@router.get("")
async def catalog(include_archived: bool = False,
                  user: dict = Depends(get_current_user)) -> dict:
    try:
        data = await knowledge_service.catalog(include_archived)
        hits = _knowledge_hits()
        counts = hits["counts"]
        rules = []
        for rule in data.get("rules") or []:
            rules.append({**rule, "hit_count": counts.get(str(rule.get("id") or ""), 0)})
        draft = data.get("draft") or {}
        state = data.get("state") or {}
        flow_running = store.has_running_flow()
        qs = queue.status()
        return {
            **draft,
            "rules": rules,
            "sections": data.get("sections") or [],
            "state": state,
            "pending": data.get("pending") or [],
            "versions": data.get("versions") or [],
            "stats": {
                "faq_rules": sum(1 for r in rules if r.get("kind") == "faq" and not r.get("archived")),
                "redlines": sum(1 for r in rules if r.get("kind") == "redline" and not r.get("archived")),
                "principles": len(draft.get("principles") or []),
                "hits": hits["total"],
            },
            "recent_hits": hits["recent"],
            "safe_window": {
                "job_safe": qs.get("current") is None and int(qs.get("depth") or 0) == 0,
                "flow_safe": not flow_running,
                "queue": qs,
                "flow_running": flow_running,
            },
            "publisher": knowledge_service.status(),
            "file": str(repo.config.KB_RUNTIME_FILE),
        }
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取知识库失败：{exc}") from exc


@router.get("/health")
async def health(user: dict = Depends(get_current_user)) -> dict:
    try:
        return await knowledge_service.health()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"知识库数据库不可用：{exc}") from exc


@router.get("/rules/{rule_id}")
async def get_rule(rule_id: str, user: dict = Depends(get_current_user)) -> dict:
    data = await catalog(include_archived=True, user=user)
    rule = next((r for r in data.get("rules") or [] if r.get("id") == rule_id), None)
    if not rule:
        raise HTTPException(status_code=404, detail="规则不存在")
    return {"rule": rule}


@router.post("/rules")
async def create_rule(body: RuleBody,
                      user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        rule = body.model_dump()
        expected = rule.pop("expected_revision", None)
        result = await knowledge_service.create_rule(
            rule, user.get("username", ""), expected,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.rule.create", body.model_dump(), "ok")
    return result


@router.put("/rules/{rule_id}")
async def update_rule(rule_id: str, body: RuleBody,
                      user: dict = Depends(require_admin_or_gm)) -> dict:
    if body.id != rule_id:
        raise HTTPException(status_code=400, detail="路径 ID 与规则 ID 不一致")
    try:
        rule = body.model_dump()
        expected = rule.pop("expected_revision", None)
        result = await knowledge_service.update_rule(
            rule_id, rule, user.get("username", ""), expected,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.rule.update",
                    body.model_dump(), "ok")
    return result


@router.post("/rules/{rule_id}/archive")
async def archive_rule(rule_id: str, body: ArchiveBody,
                       user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        result = await knowledge_service.archive_rule(
            rule_id, user.get("username", ""), body.reason, body.expected_revision,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.rule.archive",
                    {"id": rule_id, "reason": body.reason}, "ok")
    return result


@router.post("/rules/{rule_id}/restore")
async def restore_rule(rule_id: str, body: ArchiveBody,
                       user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        result = await knowledge_service.restore_rule(
            rule_id, user.get("username", ""), body.reason, body.expected_revision,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.rule.restore",
                    {"id": rule_id, "reason": body.reason}, "ok")
    return result


@router.delete("/rules/{rule_id}")
async def purge_rule(rule_id: str, reason: str = Query(default=""),
                     user: dict = Depends(require_admin)) -> dict:
    try:
        result = await knowledge_service.delete_rule(
            rule_id, user.get("username", ""), reason,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.rule.purge",
                    {"id": rule_id, "reason": reason}, "ok")
    return result


@router.put("/sections/{section}/{item_key}")
async def update_section(section: str, item_key: str, body: SectionBody,
                         user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        result = await knowledge_service.update_section(
            section, item_key, body.value, user.get("username", ""), body.sort_order,
            body.expected_revision,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.section.update",
                    {"section": section, "item_key": item_key, "value": body.value}, "ok")
    return result


@router.post("/preview")
async def preview(body: PreviewBody,
                  user: dict = Depends(get_current_user)) -> dict:
    data = await catalog(include_archived=False, user=user)
    kb_data = {
        key: data.get(key)
        for key in (
            "_meta", "version", "principles", "faq_rules", "redlines",
            "field_mappings", "parsing_rules", "guards",
        )
    }
    try:
        return await bridge.call("kb.preview", {
            "kbData": kb_data,
            "text": body.text,
            "slots": body.slots,
            "repeatCount": body.repeat_count,
        }, timeout=30)
    except BridgeError as exc:
        raise HTTPException(status_code=503, detail=f"试运行不可用：{exc}") from exc


@router.post("/publish")
async def request_publish(body: PublishBody,
                          user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        result = await knowledge_service.request_publish(
            body.safe_scope, user.get("username", ""), body.note,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.publish.request",
                    body.model_dump(), str((result.get("request") or {}).get("id") or ""))
    return result


@router.get("/publish-requests")
async def publish_requests(status: str | None = None, limit: int = 50,
                           user: dict = Depends(get_current_user)) -> dict:
    try:
        items = await knowledge_service.publish_requests(status, limit)
        return {"items": items}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取发布申请失败：{exc}") from exc


@router.post("/publish-requests/{request_id}/cancel")
async def cancel_publish(request_id: str, body: ArchiveBody,
                         user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        result = await knowledge_service.cancel_publish(
            request_id, user.get("username", ""), body.reason,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.publish.cancel",
                    {"id": request_id, "reason": body.reason}, "ok")
    return result


@router.get("/versions")
async def versions(limit: int = 50,
                   user: dict = Depends(get_current_user)) -> dict:
    try:
        return {"items": await knowledge_service.versions(limit)}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取版本失败：{exc}") from exc


@router.post("/versions/{revision_id}/rollback")
async def rollback(revision_id: int, body: PublishBody,
                   user: dict = Depends(require_admin_or_gm)) -> dict:
    try:
        result = await knowledge_service.rollback(
            revision_id, body.safe_scope, user.get("username", ""), body.note,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(user.get("username", ""), "knowledge.publish.rollback",
                    {"revision_id": revision_id, **body.model_dump()},
                    str((result.get("request") or {}).get("id") or ""))
    return result
