"""网页展示数据接口（/api/ui）——不自动触发同步，点击“立即同步”才拉取"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app import services
from app.routers.deps import api_token_guard, envelope
from app.sync import run_sync

router = APIRouter(
    prefix="/api/ui",
    tags=["web-ui"],
    dependencies=[Depends(api_token_guard)],
)


@router.get("/summary")
async def get_summary():
    data = await services.summary()
    return envelope(0, "ok", data)


@router.get("/upcs")
async def get_upcs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    status: str = Query(default=""),
    keyword: str = Query(default=""),
    remark_blank: bool = Query(default=False),
    codes: str = Query(default=""),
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
    return envelope(0, "ok", data)


@router.get("/abnormal-upcs")
async def get_abnormal_upcs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    type: str = Query(default=""),
    keyword: str = Query(default=""),
):
    data = await services.query_abnormal_upcs(
        page=page,
        page_size=page_size,
        abnormal_type=type,
        keyword=keyword,
    )
    return envelope(0, "ok", data)


@router.get("/import-errors")
async def get_import_errors(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    asin: str = Query(default=""),
    request_id: str = Query(default=""),
    date_from: str = Query(default=""),
    date_to: str = Query(default=""),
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


@router.get("/passes")
async def get_passes(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
):
    data = await services.list_passes(page=page, page_size=page_size)
    return envelope(0, "ok", data)


@router.get("/usage")
async def get_usage(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
):
    data = await services.list_usage(page=page, page_size=page_size)
    return envelope(0, "ok", data)


@router.get("/audits")
async def get_audits(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
):
    data = await services.list_audits(page=page, page_size=page_size)
    return envelope(0, "ok", data)


@router.get("/syncs")
async def get_syncs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
):
    from app import db

    page_size = min(page_size, 200)
    total = await db.fetchrow("SELECT count(*) AS n FROM sync_runs")
    rows = await db.fetch(
        """
        SELECT * FROM sync_runs
         ORDER BY id DESC
         LIMIT $1 OFFSET $2
        """,
        page_size,
        (page - 1) * page_size,
    )
    data = {
        "items": rows,
        "total": int(total["n"]) if total else 0,
        "page": page,
        "page_size": page_size,
    }
    return envelope(0, "ok", data)


@router.post("/sync")
async def manual_sync():
    result = await run_sync("manual_ui")
    code = 0 if result["status"] == "success" else 1
    return envelope(code, result.get("error") or "同步完成", result)
