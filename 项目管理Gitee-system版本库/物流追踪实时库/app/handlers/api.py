"""开放 API（/api/v1）：薄入口，只做参数校验 + 调服务 + 结构化响应。"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel, Field

from app.bootstrap import Container
from app.dates import DateParseError, to_iso
from app.exceptions import InvalidInputError
from app.handlers.deps import api_token_guard, envelope, get_container, push_token_guard
from app.logging_setup import get_run_id
from app.models.entities import DataRequestCreate
from app.models.requests import AsinQuery, PushBatchRequest

router = APIRouter(prefix="/api/v1", tags=["open-api"])


class ArrivalQueryParams(BaseModel):
    """GET 查询参数集合（参数超过 5 个一律用请求对象承载，CR-4）。"""

    asins: str = Field(default="", description="ASIN 列表，逗号/分号分隔（POST 方式无需传）")
    start_date: str | None = Field(default=None, description="到货时间起 YYYY-MM-DD")
    end_date: str | None = Field(default=None, description="到货时间止 YYYY-MM-DD")
    upcoming_only: bool = Field(default=False, description="true=只看今天及之后到货")


class ExportParams(BaseModel):
    earliest_only: bool = Field(default=False, description="true=每个 ASIN 只返回最早一条")
    start_date: str | None = None
    end_date: str | None = None
    upcoming_only: bool = False


class CostQueryParams(BaseModel):
    product_name: str = Field(default="", description="品名，包含匹配")
    sku: str = Field(default="", description="SKU，包含匹配")
    fields: str = Field(
        default="",
        description='可选，按字段名过滤的 JSON 对象，例如 {"采购总成本":"49"}',
    )
    match_mode: str = Field(default="contains", description="contains 或 exact")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)


class CostQueryBody(BaseModel):
    """POST 查询体。`fields`/`filters` 都为可选动态字段过滤对象。"""

    product_name: str = Field(default="", description="品名，包含匹配")
    sku: str = Field(default="", description="SKU，包含匹配")
    fields: dict[str, Any] = Field(
        default_factory=dict,
        description='按原字段名过滤，例如 {"是否更新":"已更新"}',
    )
    filters: dict[str, Any] = Field(
        default_factory=dict,
        description="fields 的兼容别名，两者会合并",
    )
    match_mode: str = Field(default="contains", description="contains 或 exact")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)


def _split_asins(raw: str) -> list[str]:
    items: list[str] = []
    for part in str(raw or "").replace(";", ",").replace("，", ",").split(","):
        text = part.strip().upper()
        if text and text not in items:
            items.append(text)
    return items


def _normalize_date(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    try:
        iso = to_iso(str(value).strip())
    except DateParseError as exc:
        raise InvalidInputError(f"日期格式不正确：{value}") from exc
    if not iso:
        raise InvalidInputError(f"日期格式不正确：{value}")
    return iso


def _query_result(
    container: Container, asins: list[str], params: ArrivalQueryParams
) -> dict[str, Any]:
    result = container.arrival.query(
        asins,
        start_date=_normalize_date(params.start_date),
        end_date=_normalize_date(params.end_date),
        upcoming_only=params.upcoming_only,
    )
    return envelope(result.model_dump(), meta={"run_id": get_run_id()})


def _export_result(
    container: Container, params: ExportParams, request: Request
) -> dict[str, Any]:
    start_date = _normalize_date(params.start_date)
    end_date = _normalize_date(params.end_date)
    result = container.arrival.export(
        earliest_only=params.earliest_only,
        start_date=start_date,
        end_date=end_date,
        upcoming_only=params.upcoming_only,
    )
    request_log_id = container.records.record_data_request(
        DataRequestCreate(
            endpoint=request.url.path,
            client_ip=(request.client.host if request.client else "")[:128],
            user_agent=(request.headers.get("user-agent") or "")[:512],
            earliest_only=params.earliest_only,
            start_date=start_date,
            end_date=end_date,
            upcoming_only=params.upcoming_only,
            total=result.total,
            run_id=result.run_id,
            logic_version=result.logic_version,
        )
    )
    return envelope(
        result.model_dump(by_alias=True),
        meta={"run_id": get_run_id(), "request_log_id": request_log_id},
    )


def _cost_result(
    container: Container,
    params: CostQueryParams,
    *,
    product_required: bool = False,
    sku_required: bool = False,
) -> dict[str, Any]:
    filters: dict[str, Any] = {}
    if params.fields.strip():
        try:
            parsed = json.loads(params.fields)
        except json.JSONDecodeError as exc:
            raise InvalidInputError("fields 必须是 JSON 对象") from exc
        if not isinstance(parsed, dict):
            raise InvalidInputError("fields 必须是 JSON 对象")
        filters.update(parsed)
    if params.product_name.strip():
        filters["product_name"] = params.product_name
    elif product_required:
        raise InvalidInputError("product_name 不能为空")
    if params.sku.strip():
        filters["sku"] = params.sku
    elif sku_required:
        raise InvalidInputError("sku 不能为空")
    result = container.costs.query(
        filters,
        match_mode=params.match_mode,
        page=params.page,
        page_size=params.page_size,
    )
    return envelope(result.model_dump(), meta={"run_id": get_run_id()})


def _cost_result_from_body(
    container: Container,
    body: CostQueryBody,
    *,
    product_required: bool = False,
    sku_required: bool = False,
) -> dict[str, Any]:
    filters: dict[str, Any] = dict(body.fields)
    filters.update(body.filters)
    if body.product_name.strip():
        filters["product_name"] = body.product_name
    elif product_required:
        raise InvalidInputError("product_name 不能为空")
    if body.sku.strip():
        filters["sku"] = body.sku
    elif sku_required:
        raise InvalidInputError("sku 不能为空")
    result = container.costs.query(
        filters,
        match_mode=body.match_mode,
        page=body.page,
        page_size=body.page_size,
    )
    return envelope(result.model_dump(), meta={"run_id": get_run_id()})


@router.get("/arrival/query", summary="按 ASIN 查询到货时间（支持多个，逗号分隔）")
def get_arrival_query(
    request: Request,
    params: Annotated[ArrivalQueryParams, Query()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    container = get_container(request)
    asins = _split_asins(params.asins)
    if not asins:
        raise InvalidInputError("请至少提供一个 ASIN")
    if len(asins) > container.settings.max_asins:
        raise InvalidInputError(f"单次最多查询 {container.settings.max_asins} 个 ASIN")
    return _query_result(container, asins, params)


@router.post("/arrival/query", summary="按 ASIN 列表查询到货时间（POST 方式）")
def post_arrival_query(
    request: Request,
    params: Annotated[ArrivalQueryParams, Query()],
    body: Annotated[AsinQuery, Body()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    container = get_container(request)
    asins = list(body.asins)
    if len(asins) > container.settings.max_asins:
        raise InvalidInputError(f"单次最多查询 {container.settings.max_asins} 个 ASIN")
    return _query_result(container, asins, params)


@router.get("/arrival/export", summary="导出全部货件到货记录，供其他系统同步")
def export_arrivals(
    request: Request,
    params: Annotated[ExportParams, Query()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _export_result(get_container(request), params, request)


@router.get("/arrival/all", summary="同 /arrival/export（保留别名）")
def arrival_all(
    request: Request,
    params: Annotated[ExportParams, Query()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _export_result(get_container(request), params, request)


@router.post("/records/push", summary="接收其他系统推送的物流表 JSON 数据")
def push_records(
    request: Request,
    body: Annotated[PushBatchRequest, Body()],
    dry_run: Annotated[bool, Query(description="true=只校验不入库")] = False,
    _push_guard: Annotated[None, Depends(push_token_guard)] = None,
    _api_guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    container = get_container(request)
    run_id = get_run_id()
    outcome = container.ingest.ingest_push(body, run_id=run_id, dry_run=dry_run)
    return envelope(
        {
            "push_id": outcome.push_id,
            "duplicated": outcome.duplicated,
            "source": outcome.source,
            "status": outcome.status,
            "accepted": outcome.accepted,
            "inserted": outcome.inserted,
            "updated": outcome.updated,
            "rejected": [item.model_dump() for item in outcome.rejected],
            "logic_version": outcome.logic_version,
        },
        message="修改更新成功",
        meta={"run_id": run_id, "dry_run": dry_run},
    )


@router.get("/summary", summary="系统数据概览")
def get_summary(
    request: Request,
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    container = get_container(request)
    return envelope(container.records.summary().model_dump(), meta={"run_id": get_run_id()})


@router.get("/costs", summary="查询飞书成本表，返回原始字段和包装业务字段")
def query_costs(
    request: Request,
    params: Annotated[CostQueryParams, Query()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _cost_result(get_container(request), params)


@router.post("/costs", summary="POST 查询飞书成本表，返回原始字段和包装业务字段")
def post_costs(
    request: Request,
    body: Annotated[CostQueryBody, Body()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _cost_result_from_body(get_container(request), body)


@router.get("/costs/by-product", summary="按品名查询成本表，返回原始字段和包装业务字段")
def query_costs_by_product(
    request: Request,
    params: Annotated[CostQueryParams, Query()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _cost_result(get_container(request), params, product_required=True)


@router.post("/costs/by-product", summary="POST 按品名查询成本表，返回原始字段和包装业务字段")
def post_costs_by_product(
    request: Request,
    body: Annotated[CostQueryBody, Body()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _cost_result_from_body(
        get_container(request), body, product_required=True
    )


@router.get("/costs/by-sku", summary="按 SKU 查询成本表，返回原始字段和包装业务字段")
def query_costs_by_sku(
    request: Request,
    params: Annotated[CostQueryParams, Query()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _cost_result(get_container(request), params, sku_required=True)


@router.post("/costs/by-sku", summary="POST 按 SKU 查询成本表，返回原始字段和包装业务字段")
def post_costs_by_sku(
    request: Request,
    body: Annotated[CostQueryBody, Body()],
    _guard: Annotated[None, Depends(api_token_guard)] = None,
) -> dict[str, Any]:
    return _cost_result_from_body(get_container(request), body, sku_required=True)


__all__ = ["router"]
