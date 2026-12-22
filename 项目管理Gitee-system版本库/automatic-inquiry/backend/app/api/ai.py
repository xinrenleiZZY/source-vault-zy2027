"""AI 接口：解析供应商回复 / 生成追问话术 / 查看业务知识库。"""

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import config, repo, store
from ..bridge import BridgeError, bridge
from ..knowledge_service import knowledge_service
from ..security import get_current_user

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/config")
async def get_config(user: dict = Depends(get_current_user)) -> dict:
    default = store.get_default_ai_model()
    providers = store.list_ai_providers()
    models = store.list_ai_models()
    return {
        "source": "postgresql-ai-gateway",
        "hasApiKey": any(item.get("has_api_key") for item in providers),
        "default": default,
        "models": models,
        "providers": providers,
        "routes": store.get_ai_model_routes(),
        "resolved": {
            "baseUrl": (default or {}).get("base_url") or "",
            "model": (default or {}).get("model_key") or "",
            "vision": bool((default or {}).get("supports_vision")),
            "json": bool((default or {}).get("supports_json")),
            "timeoutMs": 90000,
        },
    }


class ParseBody(BaseModel):
    reply_text: str
    inquiry: str = ""
    product: str = ""
    context: str = ""
    known: dict = {}
    page_price: float | None = None
    # 任务上下文包（都可选）：产品参考图 / 对方发的图 / 逐条原话
    product_image: str = ""
    images: list[str] = []
    utterances: list[dict] = []


@router.post("/parse")
async def parse(body: ParseBody, user: dict = Depends(get_current_user)) -> dict:
    if not body.reply_text.strip():
        raise HTTPException(status_code=400, detail="reply_text 不能为空")
    # 解析器要求"逐条原话 + 第N条证据"，所以这里也得按逐条形式传下去：
    # 调用方给了 utterances 就用它的，没给就把 reply_text 当成唯一一条。
    utterances = body.utterances or [{"time": "", "text": body.reply_text, "kind": "text"}]
    try:
        return await bridge.call("ai.parse", {
            "inquiry": body.inquiry,
            "replyText": body.reply_text,
            "product": body.product,
            "context": body.context,
            "known": body.known,
            "productImage": body.product_image,
            "images": body.images,
            "utterances": utterances,
            "opts": {"pagePrice": body.page_price},
        }, timeout=180)
    except BridgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ComposeBody(BaseModel):
    known: dict = {}
    missing: list[str] = []
    product: str = ""
    order_moq: str = ""


@router.post("/compose")
async def compose(body: ComposeBody, user: dict = Depends(get_current_user)) -> dict:
    try:
        return await bridge.call("ai.compose", body.model_dump(), timeout=180)
    except BridgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/knowledge")
async def knowledge_base(user: dict = Depends(get_current_user)) -> dict:
    """兼容旧页面：内容来自宿主侧 PostgreSQL，活动快照仍是运行时 JSON。"""
    try:
        catalog = await knowledge_service.catalog(False)
        data = catalog.get("draft") or {}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取知识库失败：{exc}") from exc

    counts: dict[str, int] = {}
    recent: list[dict] = []
    if config.IM_DB.exists():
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
        except Exception:  # noqa: BLE001 - 统计失败不影响查看规则
            pass

    rules = []
    for rule in data.get("faq_rules") or []:
        rules.append({**rule, "hit_count": counts.get(str(rule.get("id") or ""), 0)})

    return {
        **data,
        "faq_rules": rules,
        "stats": {
            "faq_rules": len(rules),
            "redlines": len(data.get("redlines") or []),
            "principles": len(data.get("principles") or []),
            "hits": sum(counts.values()),
        },
        "recent_hits": recent,
        "file": str(config.KB_RUNTIME_FILE),
        "state": catalog.get("state") or {},
        "pending": catalog.get("pending") or [],
    }
