"""开放 API（/api/v1）——供后续外部系统接入"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app import db, services
from app.routers.deps import api_token_guard, envelope, sync_first
from app.schemas import AllocateRequest, AuditRequest, ImportErrorReport
from app.sync import run_sync

router = APIRouter(
    prefix="/api/v1",
    tags=["open-api"],
    dependencies=[Depends(api_token_guard)],
)


@router.post("/sync", summary="手动触发一次同步")
async def trigger_sync(reason: str = Query(default="manual")):
    result = await run_sync(reason or "manual")
    code = 0 if result["status"] == "success" else 1
    message = "同步完成" if code == 0 else (result.get("error") or "同步失败")
    return envelope(code, message, result)


@router.get("/upc", summary="查询 UPC 使用情况（响应前先同步最新数据）")
async def query_upc(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    status: str = Query(default="", description="used=已使用 / unused=未使用 / 空=全部"),
    keyword: str = Query(default="", description="按 UPC/备注/使用人模糊搜索"),
    remark_blank: bool = Query(default=False, description="仅返回备注空白的 UPC"),
    codes: str = Query(
        default="",
        description=(
            "批量精确搜索 UPC：多个编码用空格 / 逗号 / 分号 / 换行分隔，"
            "例如 730198720076 730198720069 或 730198720076,730198720069"
        ),
    ),
    sync: dict = Depends(sync_first),
):
    code_list = services.split_codes(codes)
    data = await services.query_upc(
        page=page,
        page_size=page_size,
        status=status,
        keyword=keyword,
        remark_blank=remark_blank,
        codes=code_list or None,
    )
    return envelope(0, "ok", data, {"sync": sync})


@router.get("/upc/unused", summary="查询全部未使用 UPC（响应前先同步最新数据）")
async def query_unused(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sync: dict = Depends(sync_first),
):
    data = await services.query_upc(page=page, page_size=page_size, status="unused")
    return envelope(0, "ok", data, {"sync": sync})


@router.get("/upc/available", summary="查询可分配池：未使用且备注空白（响应前先同步）")
async def query_available(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sync: dict = Depends(sync_first),
):
    data = await services.query_upc(
        page=page, page_size=page_size, status="unused", remark_blank=True
    )
    return envelope(0, "ok", data, {"sync": sync})


@router.post(
    "/import-errors",
    summary="接收阶段二上传失败异常 ASIN JSON（直接入库，幂等）",
)
async def report_import_errors(body: ImportErrorReport):
    payload = body.model_dump(mode="json", by_alias=True)
    data = await services.report_import_errors(payload)
    return envelope(0, "ok", data)


@router.get("/import-errors", summary="拉取阶段二上传失败异常 ASIN 数据")
async def get_import_errors(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    asin: str = Query(default="", description="按 ASIN 精确筛选"),
    request_id: str = Query(default="", description="按导入批次 request_id 筛选"),
    date_from: str = Query(default="", description="起始时间（ISO，如 2026-09-08T00:00:00+08:00）"),
    date_to: str = Query(default="", description="结束时间"),
):
    data = await services.query_import_errors(
        page=page,
        page_size=page_size,
        asin=asin.strip(),
        request_id=request_id.strip(),
        date_from=date_from.strip(),
        date_to=date_to.strip(),
    )
    return envelope(0, "ok", data)


@router.post("/allocate", summary="预分配 UPC：为 ASIN 列表各分配一个通行证")
async def allocate_upc(
    body: AllocateRequest,
    sync: dict = Depends(sync_first),
):
    request_id = str(uuid.uuid4())
    data = await services.allocate_upcs(body.asins, request_id=request_id)
    return envelope(0, "ok", data, {"sync": sync})


@router.post("/audit", summary="审核确认（支持单组/多组）：核验通行证与使用结果，返回审核凭证")
async def audit(
    body: AuditRequest,
    sync: dict = Depends(sync_first),
):
    payload = body.model_dump(mode="json")
    try:
        if body.items is not None:
            if not body.items:
                raise HTTPException(status_code=400, detail="items 不能为空")
            batch_token = (body.batch_token or "").strip() or None
            items = [
                {
                    "asin": it.asin,
                    "upc": it.upc,
                    "pass_token": it.pass_token,
                    "usage_result": it.usage_result,
                }
                for it in body.items
            ]
            data = await services.audit_batch(items, batch_token=batch_token)
        else:
            if not (body.pass_token and body.asin and body.upc):
                raise HTTPException(
                    status_code=400,
                    detail="请提供单组 pass_token/asin/upc，或批量 items",
                )
            certificate = await services.audit_usage(
                pass_token_raw=body.pass_token,
                asin=body.asin,
                upc=body.upc,
                usage_result=body.usage_result,
                request_payload=payload,
                expected_request_id=(body.batch_token or "").strip() or None,
            )
            data = certificate
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return envelope(0, "ok", data, {"sync": sync})


@router.get("/audit/{audit_token}", summary="按审核凭证查询审核记录")
async def get_audit(audit_token: str):
    try:
        token = uuid.UUID(str(audit_token).strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="审核凭证格式不正确") from exc
    row = await db.fetchrow(
        "SELECT * FROM audit_records WHERE audit_token = $1", token
    )
    if not row:
        raise HTTPException(status_code=404, detail="未找到该审核记录")
    return envelope(0, "ok", row)
