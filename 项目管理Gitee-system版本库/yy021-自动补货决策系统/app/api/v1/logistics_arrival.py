"""物流实时库全量货件到货记录导出。"""

import csv
import io
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.logistics_arrival import LogisticsArrivalItem
from app.services.logistics_arrival import summarize_arrival_by_asin_time

router = APIRouter()

EXPORT_HEADERS = ["ASIN", "品名", "shipment_id", "发货量", "time"]


async def _export_rows(session: AsyncSession):
    return (
        await session.execute(
            select(LogisticsArrivalItem).order_by(
                LogisticsArrivalItem.asin,
                LogisticsArrivalItem.arrival_date,
                LogisticsArrivalItem.shipment_id,
            )
        )
    ).scalars().all()


def _pair(row: LogisticsArrivalItem) -> dict:
    return {
        "ASIN": row.asin,
        "品名": row.product_name or "",
        "shipment_id": row.shipment_id,
        "发货量": row.quantity or "",
        "time": row.arrival_date.isoformat(),
    }


def _summary_pair(row: dict) -> dict:
    return {
        "ASIN": row["asin"],
        "time": row["arrival_date"].isoformat(),
        "发货量": row["quantity"],
        "shipment_count": row["shipment_count"],
    }


@router.get("/export")
async def export_arrival_pairs(
    format: Literal["json", "csv"] = Query("json", description="json 或 csv"),
    session: AsyncSession = Depends(get_session),
):
    """导出全部唯一货件，字段与物流实时库全量接口一致。"""
    rows = await _export_rows(session)
    items = [_pair(row) for row in rows]

    if format == "csv":
        buf = io.StringIO()
        buf.write("\ufeff")
        writer = csv.writer(buf)
        writer.writerow(EXPORT_HEADERS)
        for item in items:
            writer.writerow([item[key] for key in EXPORT_HEADERS])
        filename = f"logistics_arrival_{date.today().isoformat()}.csv"
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    latest_sync = max((row.synced_at for row in rows), default=None)
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "items": items,
            "total": len(items),
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "synced_at": latest_sync.isoformat(timespec="seconds") if latest_sync else None,
        },
    }


@router.get("/summary")
async def export_arrival_summary(
    format: Literal["json", "csv"] = Query("json", description="json 或 csv"),
    session: AsyncSession = Depends(get_session),
):
    """按 (ASIN,time) 汇总发货量和货件数。"""
    rows = await _export_rows(session)
    normalized = [
        {
            "asin": row.asin,
            "shipment_id": row.shipment_id,
            "quantity": row.quantity,
            "arrival_date": row.arrival_date,
        }
        for row in rows
    ]
    summary = summarize_arrival_by_asin_time(normalized)
    items = [_summary_pair(row) for row in summary]

    if format == "csv":
        headers = ["ASIN", "time", "发货量", "shipment_count"]
        buf = io.StringIO()
        buf.write("\ufeff")
        writer = csv.writer(buf)
        writer.writerow(headers)
        for item in items:
            writer.writerow([item[key] for key in headers])
        filename = f"logistics_arrival_summary_{date.today().isoformat()}.csv"
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "items": items,
            "total": len(items),
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
    }
