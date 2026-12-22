"""导出中心 API：导出工单的提交、列表、详情、下载与删除"""

import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services import export_center

router = APIRouter()
logger = logging.getLogger(__name__)


class ExportJobCreate(BaseModel):
    """新建导出工单（页面点「导出」时提交）"""
    source: str = Field(..., description="数据来源：products=产品列表 / calculation=计算结果")
    params: dict = Field(default_factory=dict, description="与列表页一致的筛选参数")
    fields: list[str] = Field(default_factory=list, description="导出字段（空则用默认字段）")
    summary: str | None = Field(None, description="筛选条件摘要（导出中心展示）")
    source_path: str | None = Field(None, description="发起导出的页面路径")


@router.post("/jobs")
async def create_export_job(body: ExportJobCreate, session: AsyncSession = Depends(get_session)):
    """提交导出工单：立即返回工单号，文件在后台生成，完成后在导出中心下载"""
    try:
        job = await export_center.create_job(
            session,
            source=body.source,
            params=body.params,
            fields=body.fields,
            summary=body.summary,
            source_path=body.source_path,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return job


@router.get("/jobs")
async def list_export_jobs(
    limit: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """导出工单列表（按创建时间倒序，含进度/行数/文件大小）"""
    return {"items": await export_center.list_jobs(session, limit=limit)}


@router.get("/jobs/{job_id}")
async def get_export_job(job_id: str, session: AsyncSession = Depends(get_session)):
    """单个导出工单详情（前端轮询进度用）"""
    job = await export_center.get_job(session, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="导出工单不存在")
    return export_center.job_to_dict(job)


@router.get("/jobs/{job_id}/download")
async def download_export_job(job_id: str, session: AsyncSession = Depends(get_session)):
    """下载工单生成的导出文件（仅已完成工单；文件名与工单一致）"""
    job = await export_center.get_job(session, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="导出工单不存在")
    if job.status != "done" or not job.file_path or not os.path.exists(job.file_path):
        raise HTTPException(status_code=409, detail=f"工单未完成，暂不可下载（当前状态：{export_center.STATUS_LABELS.get(job.status, job.status)}）")
    with open(job.file_path, "rb") as f:
        content = f.read()
    filename = job.file_name or os.path.basename(job.file_path)
    ext = os.path.splitext(filename)[1].lower()
    media_type = {
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
    }.get(ext, "text/csv; charset=utf-8")
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/jobs/{job_id}")
async def delete_export_job(job_id: str, session: AsyncSession = Depends(get_session)):
    """删除工单（连同落盘文件）"""
    if not await export_center.delete_job(session, job_id):
        raise HTTPException(status_code=404, detail="导出工单不存在")
    return {"message": "导出工单已删除", "job_id": job_id}


@router.get("/sources")
async def list_export_sources():
    """支持导出的来源页面清单（前端展示/校验用）"""
    return {
        "items": [
            {"source": k, "label": v["label"], "path": v["path"]}
            for k, v in export_center.SOURCE_META.items()
        ]
    }
