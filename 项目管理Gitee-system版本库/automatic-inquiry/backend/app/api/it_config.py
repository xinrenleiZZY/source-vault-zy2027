"""IT 配置中心：飞书应用机器人、群和默认路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import ai_catalog, ai_gateway, ai_usage, store
from ..security import get_current_user, require_admin_or_gm


router = APIRouter(prefix="/api/it", tags=["it-config"])


class FeishuAppBody(BaseModel):
    app_id: str = Field(min_length=1)
    name: str = ""
    secret: str = ""
    enabled: bool = True


class FeishuGroupBody(BaseModel):
    chat_id: str = Field(min_length=1)
    name: str = ""
    description: str = ""
    enabled: bool = True


class FeishuConfigBody(BaseModel):
    default_chat_id: str = ""
    alert_chat_ids: list[str] = Field(default_factory=list)
    group_whitelist: list[str] = Field(default_factory=list)
    receive_id_type: str = "chat_id"


class AIModelBody(BaseModel):
    provider_id: str = Field(min_length=1)
    provider_name: str = ""
    base_url: str = ""
    api_key: str = ""
    model_key: str = Field(min_length=1)
    display_name: str = ""
    context_window: int | None = Field(default=None, ge=1)
    max_output_tokens: int = Field(default=4096, ge=1, le=128000)
    supports_vision: bool = False
    supports_json: bool = True
    input_price: float | None = Field(default=None, ge=0)
    output_price: float | None = Field(default=None, ge=0)
    currency: str = "CNY"
    enabled: bool = True
    is_default: bool = False
    config: dict = Field(default_factory=dict)


class AIModelUpdateBody(AIModelBody):
    api_key: str = ""


class AIRoutesBody(BaseModel):
    routes: dict[str, int | None]


class AIModelTestBody(BaseModel):
    model_id: int


@router.get("/feishu")
async def get_feishu_config(user: dict = Depends(get_current_user)) -> dict:
    return {
        "apps": store.list_feishu_apps(True),
        "groups": store.list_feishu_groups(True),
        "config": store.get_feishu_config(),
    }


@router.get("/ai")
async def get_ai_config_admin(
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    return {
        "providers": store.list_ai_providers(True),
        "models": store.list_ai_models(True),
        "routes": store.get_ai_model_routes(),
        "default_model": store.get_default_ai_model(),
        "presets": ai_catalog.PROVIDER_PRESETS,
        "route_labels": ai_catalog.AI_ROUTE_LABELS,
    }


def _provider_for_body(body: AIModelBody) -> tuple[str, str, str]:
    existing = store.get_ai_provider(body.provider_id)
    preset = ai_catalog.preset(body.provider_id) or {}
    provider_id = str(body.provider_id).strip()
    provider_name = (
        body.provider_name.strip()
        or str((existing or {}).get("name") or "")
        or str(preset.get("name") or "")
        or provider_id
    )
    base_url = (
        body.base_url.strip()
        or str((existing or {}).get("base_url") or "")
        or str(preset.get("base_url") or "")
    )
    if not base_url:
        raise HTTPException(status_code=400, detail="模型服务地址不能为空")
    return provider_name, base_url, provider_id


@router.post("/ai/models")
async def create_ai_model(
    body: AIModelBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    provider_name, base_url, provider_id = _provider_for_body(body)
    existing = store.get_ai_provider(provider_id)
    if not existing and not body.api_key.strip():
        raise HTTPException(status_code=400, detail="首次配置该厂商必须填写 API Key")
    try:
        store.upsert_ai_provider(
            provider_id,
            provider_name,
            base_url,
            api_key=body.api_key.strip() or None,
            protocol="openai_compatible",
            enabled=True,
            extra=body.config,
        )
        item = store.create_ai_model({
            **body.model_dump(exclude={"api_key", "provider_name", "base_url"}),
            "display_name": body.display_name or body.model_key,
        })
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""),
        "ai.model.create",
        {
            "model_id": item["id"],
            "provider_id": item["provider_id"],
            "model_key": item["model_key"],
            "secret_changed": bool(body.api_key),
        },
        "ok",
    )
    return {"item": item}


@router.put("/ai/models/{model_id}")
async def update_ai_model(
    model_id: int,
    body: AIModelUpdateBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    provider_name, base_url, provider_id = _provider_for_body(body)
    existing = store.get_ai_provider(provider_id)
    if not existing and not body.api_key.strip():
        raise HTTPException(status_code=400, detail="首次配置该厂商必须填写 API Key")
    try:
        store.upsert_ai_provider(
            provider_id,
            provider_name,
            base_url,
            api_key=body.api_key.strip() or None,
            protocol="openai_compatible",
            enabled=True,
            extra=body.config,
        )
        item = store.update_ai_model(model_id, {
            **body.model_dump(exclude={"api_key", "provider_name", "base_url"}),
            "provider_id": provider_id,
            "display_name": body.display_name or body.model_key,
        })
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""),
        "ai.model.update",
        {
            "model_id": model_id,
            "provider_id": provider_id,
            "model_key": body.model_key,
            "secret_changed": bool(body.api_key),
        },
        "ok",
    )
    return {"item": item}


@router.delete("/ai/models/{model_id}")
async def delete_ai_model(
    model_id: int,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    try:
        deleted = store.delete_ai_model(model_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="模型不存在")
    store.add_audit(
        user.get("username", ""), "ai.model.delete",
        {"model_id": model_id}, "ok",
    )
    return {"deleted": True, "model_id": model_id}


@router.post("/ai/models/{model_id}/default")
async def set_default_ai_model(
    model_id: int,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    try:
        store.set_ai_default_model(model_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""), "ai.model.default",
        {"model_id": model_id}, "ok",
    )
    return {"ok": True, "model": store.get_ai_model(model_id)}


@router.put("/ai/routes")
async def update_ai_routes(
    body: AIRoutesBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    try:
        routes = store.update_ai_model_routes(body.routes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""), "ai.routes.update", body.routes, "ok"
    )
    return {"routes": routes}


@router.post("/ai/models/test")
async def test_ai_model(
    body: AIModelTestBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    if not store.get_ai_model(body.model_id):
        raise HTTPException(status_code=404, detail="模型不存在")
    try:
        result = await ai_gateway.chat(
            route_key="connectivity_test",
            messages=[
                {"role": "system", "content": "你是连通性测试助手。"},
                {
                    "role": "user",
                    "content": "只回复 OK，不要输出其它内容。",
                },
            ],
            temperature=0,
            max_tokens=64,
            model_id=body.model_id,
            trace={
                "account_id": "system",
                "source": "connectivity_test",
                "meta": {"username": user.get("username", "")},
            },
        )
    except ai_gateway.AIGatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "ok": True,
        "content": result["content"],
        "model": result["model"],
        "provider_name": result["provider_name"],
        "usage": result["usage"],
    }


@router.get("/ai/usage")
async def get_ai_usage(
    frm: int | None = None,
    to: int | None = None,
    provider_id: str = "",
    model_config_id: int | None = None,
    source: str = "",
    account_id: str = "",
    portal_username: str = "",
    status: str = "",
    limit: int = 100,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    filters = {
        "frm": frm, "to": to, "provider_id": provider_id,
        "model_config_id": model_config_id, "source": source,
        "account_id": account_id, "portal_username": portal_username,
        "status": status,
    }
    return {
        **ai_usage.usage_overview(**filters),
        "items": ai_usage.list_calls(limit=limit, **filters),
    }


@router.post("/feishu/apps")
async def create_feishu_app(
    body: FeishuAppBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    try:
        item = store.create_feishu_app(body.app_id, body.name, body.secret)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""), "feishu.app.create",
        {"app_id": body.app_id, "name": body.name}, "ok",
    )
    return {"item": item}


@router.put("/feishu/apps/{app_id}")
async def update_feishu_app(
    app_id: str,
    body: FeishuAppBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    try:
        item = store.update_feishu_app(
            app_id,
            name=body.name or None,
            secret=body.secret if body.secret else None,
            enabled=body.enabled,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""), "feishu.app.update",
        {"app_id": app_id, "name": body.name, "secret_changed": bool(body.secret)},
        "ok",
    )
    return {"item": item}


@router.delete("/feishu/apps/{app_id}")
async def delete_feishu_app(
    app_id: str,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    if not store.delete_feishu_app(app_id):
        raise HTTPException(status_code=404, detail="飞书应用不存在")
    store.add_audit(
        user.get("username", ""), "feishu.app.delete", {"app_id": app_id}, "ok"
    )
    return {"deleted": True, "app_id": app_id}


@router.post("/feishu/groups")
async def save_feishu_group(
    body: FeishuGroupBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    item = store.upsert_feishu_group(
        body.chat_id, body.name, body.description, body.enabled
    )
    store.add_audit(
        user.get("username", ""), "feishu.group.save",
        {"chat_id": body.chat_id, "name": body.name}, "ok",
    )
    return {"item": item}


@router.delete("/feishu/groups/{chat_id}")
async def delete_feishu_group(
    chat_id: str,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    if not store.delete_feishu_group(chat_id):
        raise HTTPException(status_code=404, detail="飞书群不存在")
    store.add_audit(
        user.get("username", ""), "feishu.group.delete",
        {"chat_id": chat_id}, "ok",
    )
    return {"deleted": True, "chat_id": chat_id}


@router.put("/feishu/config")
async def update_feishu_config(
    body: FeishuConfigBody,
    user: dict = Depends(require_admin_or_gm),
) -> dict:
    try:
        config = store.update_feishu_config(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.add_audit(
        user.get("username", ""), "feishu.config.update",
        body.model_dump(), "ok",
    )
    return {"config": config}
