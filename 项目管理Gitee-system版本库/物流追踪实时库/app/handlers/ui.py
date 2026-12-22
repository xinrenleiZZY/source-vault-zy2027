"""网页数据接口（/api/ui）：与开放 API 同一套令牌守卫（默认拒绝，SR-3）。"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.exceptions import InvalidInputError
from app.handlers.deps import api_token_guard, envelope, get_container
from app.logging_setup import get_run_id
from app.models.entities import RecordsFilter

router = APIRouter(prefix="/api/ui", tags=["web-ui"], dependencies=[Depends(api_token_guard)])


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)


class RecordsParams(BaseModel):
    asin: str = Field(default="")
    shipment_id: str = Field(default="")
    keyword: str = Field(default="")
    has_eta: str = Field(default="", description="空=全部 / true=有到港时间 / false=无")
    eta_from: str = Field(default="")
    eta_to: str = Field(default="")
    source_file: str = Field(default="")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)

    def has_eta_value(self) -> bool | None:
        text = self.has_eta.strip().lower()
        if text in ("", "all"):
            return None
        if text == "true":
            return True
        if text == "false":
            return False
        raise InvalidInputError("has_eta 只能是空、true 或 false")


class CostsParams(BaseModel):
    product_name: str = Field(default="")
    sku: str = Field(default="")
    fields: str = Field(default="")
    match_mode: str = Field(default="contains")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)


@router.get("/summary")
def ui_summary(request: Request) -> dict[str, Any]:
    container = get_container(request)
    return envelope(container.records.summary().model_dump(), meta={"run_id": get_run_id()})


@router.get("/import-logs")
def ui_import_logs(
    request: Request,
    params: Annotated[PageParams, Query()],
) -> dict[str, Any]:
    container = get_container(request)
    page = container.records.import_batches(page=params.page, page_size=params.page_size)
    return envelope(page.model_dump())


@router.get("/push-logs")
def ui_push_logs(
    request: Request,
    params: Annotated[PageParams, Query()],
) -> dict[str, Any]:
    container = get_container(request)
    page = container.records.push_batches(page=params.page, page_size=params.page_size)
    return envelope(page.model_dump())


@router.get("/request-logs")
def ui_request_logs(
    request: Request,
    params: Annotated[PageParams, Query()],
) -> dict[str, Any]:
    container = get_container(request)
    page = container.records.data_requests(page=params.page, page_size=params.page_size)
    return envelope(page.model_dump())


@router.get("/records")
def ui_records(
    request: Request,
    params: Annotated[RecordsParams, Query()],
) -> dict[str, Any]:
    container = get_container(request)
    page = container.records.query(
        RecordsFilter(
            asin=params.asin,
            shipment_id=params.shipment_id,
            keyword=params.keyword,
            has_eta=params.has_eta_value(),
            eta_from=params.eta_from,
            eta_to=params.eta_to,
            source_file=params.source_file,
            page=params.page,
            page_size=params.page_size,
        )
    )
    return envelope(page.model_dump())


@router.get("/costs/meta")
def ui_cost_meta(request: Request) -> dict[str, Any]:
    container = get_container(request)
    return envelope(container.costs.meta().model_dump(), meta={"run_id": get_run_id()})


@router.get("/costs")
def ui_costs(
    request: Request,
    params: Annotated[CostsParams, Query()],
) -> dict[str, Any]:
    container = get_container(request)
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
    if params.sku.strip():
        filters["sku"] = params.sku
    page = container.costs.query(
        filters,
        match_mode=params.match_mode,
        page=params.page,
        page_size=params.page_size,
    )
    return envelope(page.model_dump(), meta={"run_id": get_run_id()})


@router.post("/costs/sync")
def ui_cost_sync(request: Request) -> dict[str, Any]:
    container = get_container(request)
    result = container.costs.sync(trigger_type="manual", run_id=get_run_id())
    return envelope(
        result.model_dump(),
        message="飞书成本表同步完成",
        meta={"run_id": get_run_id()},
    )


__all__ = ["router"]
