"""飞书知识库查询 API（供小汇和外部系统调用）。"""
from __future__ import annotations

import json
import os
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.services import feishu_knowledge

router = APIRouter(prefix="/knowledge/feishu", tags=["feishu-knowledge"])


def _utf8_json(data: dict) -> Response:
    return Response(
        content=json.dumps(data, ensure_ascii=True),
        media_type="application/json; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


def require_api_token(x_api_token: str | None = Header(None, alias="X-API-Token")) -> None:
    expected = os.getenv("API_AUTH_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "未配置 API_AUTH_TOKEN，知识库 API 暂不可用",
        )
    if not x_api_token or not secrets.compare_digest(x_api_token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "X-API-Token 无效")


class KnowledgeQueryRequest(BaseModel):
    query: str | None = Field(None, description="单个查询")
    queries: list[str] = Field(default_factory=list, max_length=10, description="多个查询")
    sources: list[str] = Field(default_factory=list, description="来源名称；空=全部")
    space_ids: list[str] = Field(default_factory=list, description="可选：只查指定知识空间")
    limit: int = Field(10, ge=1, le=50)
    include_content: bool = False
    deep_search: bool = True
    max_content_chars: int = Field(6000, ge=200, le=30000)


class CredentialLookupRequest(BaseModel):
    name: str | None = None
    names: list[str] = Field(default_factory=list, max_length=20)
    app_id: str | None = None
    app_ids: list[str] = Field(default_factory=list, max_length=20)
    feishu_bot_name: str | None = None
    feishu_bot_names: list[str] = Field(default_factory=list, max_length=20)
    feishu_app_id: str | None = None
    feishu_app_ids: list[str] = Field(default_factory=list, max_length=20)
    include_secret: bool = False


@router.get("/sources")
async def list_sources() -> Response:
    sources = feishu_knowledge.public_sources()
    return _utf8_json({
        "items": sources,
        "total": len(sources),
        "secrets_exposed": False,
    })


@router.get("/health")
async def source_health() -> Response:
    return _utf8_json({"items": await feishu_knowledge.source_health()})


@router.get("/credentials", dependencies=[Depends(require_api_token)])
async def credential_records(
    name: str | None = Query(None, max_length=200),
    names: list[str] = Query(default=[]),
    app_id: str | None = Query(None, max_length=200),
    app_ids: list[str] = Query(default=[]),
    feishu_bot_name: str | None = Query(None, max_length=200),
    feishu_bot_names: list[str] = Query(default=[]),
    feishu_app_id: str | None = Query(None, max_length=200),
    feishu_app_ids: list[str] = Query(default=[]),
    include_secret: bool = Query(False),
) -> Response:
    selected_names = (
        ([name] if name else [])
        + list(names)
        + ([feishu_bot_name] if feishu_bot_name else [])
        + list(feishu_bot_names)
    )
    selected_app_ids = (
        ([app_id] if app_id else [])
        + list(app_ids)
        + ([feishu_app_id] if feishu_app_id else [])
        + list(feishu_app_ids)
    )
    items = feishu_knowledge.credential_records(
        [value for value in selected_names if value],
        [value for value in selected_app_ids if value],
        include_secret=include_secret,
    )
    return _utf8_json({
        "items": items,
        "total": len(items),
        "query": {
            "names": selected_names,
            "app_ids": selected_app_ids,
            "feishu_bot_name": feishu_bot_name,
            "feishu_bot_names": feishu_bot_names,
            "feishu_app_id": feishu_app_id,
            "feishu_app_ids": feishu_app_ids,
        },
        "app_secrets_exposed": include_secret,
        "note": "凭证接口需要 X-API-Token；include_secret=true 时才返回 App Secret。",
    })


@router.post("/credentials", dependencies=[Depends(require_api_token)])
async def credential_records_post(req: CredentialLookupRequest | None = None) -> Response:
    """POST 与 GET 返回相同记录；请求体可为空对象。"""
    names = (
        ([req.name] if req and req.name else [])
        + (req.names if req else [])
        + ([req.feishu_bot_name] if req and req.feishu_bot_name else [])
        + (req.feishu_bot_names if req else [])
    )
    app_ids = (
        ([req.app_id] if req and req.app_id else [])
        + (req.app_ids if req else [])
        + ([req.feishu_app_id] if req and req.feishu_app_id else [])
        + (req.feishu_app_ids if req else [])
    )
    items = feishu_knowledge.credential_records(
        [name for name in names if name],
        [app_id for app_id in app_ids if app_id],
        include_secret=bool(req and req.include_secret),
    )
    return _utf8_json({
        "items": items,
        "total": len(items),
        "query": {
            "names": names,
            "app_ids": app_ids,
            "feishu_bot_name": req.feishu_bot_name if req else None,
            "feishu_bot_names": req.feishu_bot_names if req else [],
            "feishu_app_id": req.feishu_app_id if req else None,
            "feishu_app_ids": req.feishu_app_ids if req else [],
        },
        "app_secrets_exposed": bool(req and req.include_secret),
        "note": "凭证接口需要 X-API-Token；include_secret=true 时才返回 App Secret。",
    })


@router.post("/query")
async def query_knowledge(req: KnowledgeQueryRequest) -> Response:
    queries = [req.query or "", *req.queries]
    try:
        result = await feishu_knowledge.search(
            queries,
            req.sources,
            space_ids=req.space_ids or None,
            limit=req.limit,
            include_content=req.include_content,
            deep_search=req.deep_search,
            max_content_chars=req.max_content_chars,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return _utf8_json({"ok": True, **result})


@router.get("/query")
async def query_knowledge_get(
    q: str = Query(..., min_length=1),
    sources: list[str] = Query(default=[]),
    limit: int = Query(10, ge=1, le=50),
    deep_search: bool = True,
    include_content: bool = False,
) -> Response:
    try:
        result = await feishu_knowledge.search(
            [q],
            sources,
            limit=limit,
            include_content=include_content,
            deep_search=deep_search,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    group = result["queries"][0]
    return _utf8_json({
        "ok": True,
        "query": q,
        **group,
        "missing_sources": result["missing_sources"],
        "source_count": result["source_count"],
    })
