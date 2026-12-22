"""导出中心：导出工单的创建、后台生成、查询与清理

流程：页面点「导出」→ POST 建工单（pending）→ 后台 asyncio 任务取数 + 分块写 CSV，
过程中持续更新进度（pending → running → done/failed）→ 导出中心列表展示并从工单下载文件。

- 取数口径与列表页完全一致（产品列表走 `products.build_export_items`，计算结果走
  `calculation._overview_page`），因此"导出的就是当前筛选结果"。
- 文件落盘到 `settings.EXPORT_DIR`（默认 <项目根>/exports，容器内由 compose 挂载持久化）。
- 超期工单（EXPORT_JOB_RETENTION_DAYS，默认 7 天）在新建工单时顺带清理行与文件。
"""

import asyncio
import csv
import json
import logging
import os
import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session_factory
from app.models.export_job import ExportJob

logger = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 支持的导出来源（页面）与各自接受的筛选参数（其余参数忽略，避免脏参数影响口径）
SOURCE_META: dict[str, dict] = {
    "products": {
        "label": "产品列表",
        "path": "/products",
        "params": ("keyword", "asins", "status", "life_cycle", "product_level", "category", "product_type", "operator", "filters"),
        "file_prefix": "products",
    },
    "product_costs": {
        "label": "产品成本管理",
        "path": "/product-costs",
        "params": ("keyword", "asins", "status", "life_cycle", "product_level", "category", "product_type", "operator", "filters", "mode"),
        "file_prefix": "product_costs",
    },
    "calculation": {
        "label": "计算结果",
        "path": "/calculation",
        "params": (
            "keyword", "asins", "operator", "product_level", "life_cycle", "purchase_level",
            "calc_date", "calc_date_from", "calc_date_to",
        ),
        "file_prefix": "calc_results",
    },
    "semantic_classifications": {
        "label": "缓存天数语义分类",
        "path": "/semantic-classifications",
        "params": (),
        "file_prefix": "semantic_classifications",
    },
    "category_semantics": {
        "label": "二级分类语义分析",
        "path": "/category-semantics",
        "params": ("only_lantern", "keyword"),
        "file_prefix": "category_semantics",
    },
    "asin_list": {
        "label": "ASIN列表",
        "path": "/asin-list",
        "params": ("tab", "keyword"),
        "file_prefix": "asin_list",
    },
    "category_leadtimes": {
        "label": "分类工期",
        "path": "/category-leadtimes",
        "params": (),
        "file_prefix": "category_leadtimes",
    },
    "inventory_health": {
        "label": "库存健康分析",
        "path": "/inventory",
        "params": ("keyword", "operator", "urgency", "purchase_level"),
        "file_prefix": "inventory_health",
    },
}

STATUS_LABELS = {"pending": "排队中", "running": "生成中", "done": "已完成", "failed": "失败"}

# 写盘时每写多少行刷一次进度
PROGRESS_CHUNK = 200


def export_dir() -> str:
    """导出文件目录（不存在则创建）"""
    d = (getattr(settings, "EXPORT_DIR", "") or "").strip() or os.path.join(ROOT, "exports")
    os.makedirs(d, exist_ok=True)
    return d


def _dumps(v) -> str | None:
    if v is None:
        return None
    try:
        return json.dumps(v, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(v)


def _loads(s: str | None):
    if not s:
        return None
    try:
        return json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return None


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() if v else None


def job_to_dict(job: ExportJob) -> dict:
    """工单对外结构（列表/详情/创建返回统一用这个）"""
    fields = _loads(job.fields_json) or []
    file_ok = bool(job.file_path) and os.path.exists(job.file_path)
    return {
        "job_id": job.job_id,
        "source": job.source,
        "source_label": job.source_label,
        "source_path": job.source_path,
        "params_summary": job.params_summary,
        "params": _loads(job.params_json) or {},
        "fields": fields,
        "field_count": len(fields),
        "status": job.status,
        "status_label": STATUS_LABELS.get(job.status, job.status),
        "progress": int(job.progress or 0),
        "stage": job.stage,
        "total_rows": job.total_rows,
        "file_name": job.file_name,
        "file_size": int(job.file_size or 0),
        "error_message": job.error_message,
        "downloadable": job.status == "done" and file_ok,
        "created_at": _iso(job.created_at),
        "started_at": _iso(job.started_at),
        "finished_at": _iso(job.finished_at),
    }


async def _update(job_id: str, **fields) -> None:
    """短会话更新工单字段（后台任务专用，逐段提交以便前端看到进度）"""
    async with async_session_factory() as s:
        job = (await s.execute(select(ExportJob).where(ExportJob.job_id == job_id))).scalar_one_or_none()
        if not job:
            return
        for k, v in fields.items():
            setattr(job, k, v)
        await s.commit()


def _pick(params: dict, keys) -> dict:
    return {k: params.get(k) for k in keys if params.get(k) not in (None, "")}


def _xlsx_safe(value):
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


async def _run_cost_export(job: ExportJob) -> tuple[int, str, str]:
    """生成成本表模板或全字段数据文件，返回行数、文件名、路径。"""
    from openpyxl import Workbook

    params = _loads(job.params_json) or {}
    mode = str(params.get("mode") or "data")
    if mode == "template":
        from app.api.v1.product_costs import COST_TEMPLATE_FIELDS, COST_TEMPLATE_HEADER_MAP

        keys = COST_TEMPLATE_FIELDS
        labels = COST_TEMPLATE_HEADER_MAP
        items: list[dict] = []
        prefix = "cost_table_template"
    else:
        from app.api.v1.product_costs import (
            COST_FULL_EXPORT_FIELDS,
            COST_FULL_EXPORT_HEADER_MAP,
            build_cost_export_items,
        )

        keys = COST_FULL_EXPORT_FIELDS
        labels = COST_FULL_EXPORT_HEADER_MAP
        picked = _pick(params, SOURCE_META["product_costs"]["params"])
        picked.pop("mode", None)
        async with async_session_factory() as session:
            items = await build_cost_export_items(session, **picked)
        prefix = "product_costs"

    await _update(job.job_id, progress=45, stage=f"生成 Excel（{len(items)} 行）")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "成本表模板" if mode == "template" else "产品成本"
    sheet.append([labels[key] for key in keys])
    if mode == "template":
        sheet.append([None for _ in keys])
    for item in items:
        row = []
        for key in keys:
            value = item.get(key)
            if key in (
                "is_peak", "is_storage_peak", "sea_profitable",
                "air_profitable", "express_profitable", "all_profitable",
            ):
                value = "是" if value is True else ("否" if value is False else "")
            row.append(_xlsx_safe(value))
        sheet.append(row)

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        max_len = max((len(str(cell.value)) if cell.value is not None else 0) for cell in column)
        sheet.column_dimensions[column[0].column_letter].width = min(max(max_len + 2, 10), 32)

    now = datetime.now()
    job_date = (job.created_at or now).strftime("%Y-%m-%d")
    file_name = f"{prefix}_{job_date}_{job.job_id}.xlsx"
    file_path = os.path.join(export_dir(), file_name)
    workbook.save(file_path)
    return len(items), file_name, file_path


async def _build_dataset(session: AsyncSession, job: ExportJob):
    """按工单的 source/params 取全量数据，返回 (items, keys, labels, value_fn)"""
    params = _loads(job.params_json) or {}
    fields = _loads(job.fields_json) or []

    if job.source == "products":
        from app.api.v1.products import EXPORT_FIELD_LABELS, _export_value, build_export_items, resolve_export_keys

        items = await build_export_items(session, **_pick(params, SOURCE_META["products"]["params"]))
        return items, resolve_export_keys(fields), EXPORT_FIELD_LABELS, _export_value

    if job.source == "calculation":
        from app.api.v1.calculation import (
            CALC_EXPORT_FIELD_LABELS,
            _calc_export_value,
            _overview_page,
            _parse_query_date,
            resolve_export_keys,
        )

        rest = _pick(params, SOURCE_META["calculation"]["params"])
        query_date = _parse_query_date(rest.pop("calc_date", None))
        date_from = _parse_query_date(rest.pop("calc_date_from", None), "calc_date_from")
        date_to = _parse_query_date(rest.pop("calc_date_to", None), "calc_date_to")
        _total, items = await _overview_page(
            session, query_date=query_date, date_from=date_from, date_to=date_to, **rest
        )
        return items, resolve_export_keys(fields), CALC_EXPORT_FIELD_LABELS, _calc_export_value

    # ── 各列表页新增的来源（缓存天数语义分类 / 二级分类语义 / ASIN列表 / 分类工期 / 库存健康）──
    from app.services.export_sources import SOURCES as PAGE_SOURCES

    spec = PAGE_SOURCES.get(job.source)
    if spec is not None:
        picked = _pick(params, SOURCE_META[job.source]["params"])
        items = await spec.builder(session, **picked)
        return items, spec.load(fields), spec.fields, spec.value

    raise ValueError(f"不支持的导出来源：{job.source}")


async def _run(job_id: str) -> None:
    """后台生成导出文件（进度：5% 解析 → 10% 取数 → 30% 起写盘 → 100% 完成）"""
    try:
        await _update(job_id, status="running", started_at=datetime.now(), progress=5, stage="解析筛选条件")
        async with async_session_factory() as s:
            job = (await s.execute(select(ExportJob).where(ExportJob.job_id == job_id))).scalar_one_or_none()
            if not job:
                return
            await _update(job_id, progress=10, stage="查询数据（与列表同口径）")
            if job.source == "product_costs":
                total, file_name, file_path = await _run_cost_export(job)
                await _update(
                    job_id, status="done", progress=100, stage="已完成",
                    total_rows=total, file_name=file_name, file_path=file_path,
                    file_size=os.path.getsize(file_path), finished_at=datetime.now(),
                )
                logger.info("成本表导出工单完成 job_id=%s rows=%s", job_id, total)
                return
            items, keys, labels, value_fn = await _build_dataset(s, job)
            meta = SOURCE_META.get(job.source, {})

        total = len(items)
        now = datetime.now()
        job_date = (job.created_at or now).strftime("%Y-%m-%d")
        file_name = f"{meta.get('file_prefix', job.source)}_{job_date}_{job_id}.csv"
        file_path = os.path.join(export_dir(), file_name)

        await _update(job_id, progress=30, stage="生成 CSV", total_rows=total)

        with open(file_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([labels[k] for k in keys])
            for i, item in enumerate(items, 1):
                writer.writerow([value_fn(item, k) for k in keys])
                if total and i % PROGRESS_CHUNK == 0:
                    await _update(job_id, progress=30 + int(65 * i / total))

        await _update(
            job_id, status="done", progress=100, stage="已完成",
            file_name=file_name, file_path=file_path,
            file_size=os.path.getsize(file_path), finished_at=datetime.now(),
        )
        logger.info("导出工单完成 job_id=%s source=%s rows=%s fields=%s", job_id, job.source, total, len(keys))
    except Exception as e:  # noqa: BLE001
        logger.error("导出工单失败 job_id=%s: %s", job_id, e)
        try:
            await _update(job_id, status="failed", stage="失败", error_message=str(e)[:2000], finished_at=datetime.now())
        except Exception as inner:  # noqa: BLE001
            logger.error("导出工单失败状态落库也失败 job_id=%s: %s", job_id, inner)


async def create_job(
    session: AsyncSession,
    *,
    source: str,
    params: dict | None = None,
    fields: list | None = None,
    summary: str | None = None,
    source_path: str | None = None,
) -> dict:
    """建工单并立即返回（生成在后台进行）"""
    meta = SOURCE_META.get(source)
    if not meta:
        raise ValueError(f"不支持的导出来源：{source}（可选：{'/'.join(SOURCE_META)}）")
    if source == "product_costs":
        from app.api.v1.product_costs import COST_FULL_EXPORT_FIELDS, COST_TEMPLATE_FIELDS

        mode = (params or {}).get("mode")
        fields = COST_TEMPLATE_FIELDS if mode == "template" else COST_FULL_EXPORT_FIELDS

    job = ExportJob(
        job_id=uuid.uuid4().hex[:12],
        source=source,
        source_label=meta["label"],
        source_path=(source_path or meta["path"])[:255],
        params_json=_dumps(params or {}),
        params_summary=(summary or "")[:2000] or None,
        fields_json=_dumps(list(fields or [])),
        status="pending",
        progress=0,
        stage="排队中",
        created_at=datetime.now(),
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)
    result = job_to_dict(job)

    asyncio.create_task(_run(job.job_id))
    asyncio.create_task(cleanup_expired())
    return result


async def list_jobs(session: AsyncSession, limit: int = 100) -> list[dict]:
    rows = (await session.execute(
        select(ExportJob).order_by(desc(ExportJob.created_at)).limit(limit)
    )).scalars().all()
    return [job_to_dict(j) for j in rows]


async def get_job(session: AsyncSession, job_id: str) -> ExportJob | None:
    return (await session.execute(select(ExportJob).where(ExportJob.job_id == job_id))).scalar_one_or_none()


async def delete_job(session: AsyncSession, job_id: str) -> bool:
    """删除工单（连同落盘文件）"""
    job = await get_job(session, job_id)
    if not job:
        return False
    path = job.file_path
    await session.execute(delete(ExportJob).where(ExportJob.job_id == job_id))
    await session.commit()
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError as e:  # noqa: PERF203
            logger.warning("删除导出文件失败 path=%s: %s", path, e)
    return True


async def cleanup_expired(days: int | None = None) -> int:
    """清理超期工单与文件（新建工单时顺带执行，best-effort）"""
    keep_days = int(days if days is not None else getattr(settings, "EXPORT_JOB_RETENTION_DAYS", 7) or 7)
    if keep_days <= 0:
        return 0
    try:
        deadline = datetime.now() - timedelta(days=keep_days)
        async with async_session_factory() as s:
            rows = (await s.execute(select(ExportJob).where(ExportJob.created_at < deadline))).scalars().all()
            if not rows:
                return 0
            for job in rows:
                if job.file_path and os.path.exists(job.file_path):
                    try:
                        os.remove(job.file_path)
                    except OSError as e:  # noqa: PERF203
                        logger.warning("清理导出文件失败 path=%s: %s", job.file_path, e)
            await s.execute(delete(ExportJob).where(ExportJob.created_at < deadline))
            await s.commit()
        logger.info("导出工单清理：删除 %s 条超期工单（保留 %s 天）", len(rows), keep_days)
        return len(rows)
    except Exception as e:  # noqa: BLE001
        logger.warning("导出工单清理失败: %s", e)
        return 0


async def mark_interrupted() -> int:
    """启动时把上次进程遗留的 pending/running 工单标记为失败（生成任务已随进程消失）"""
    try:
        async with async_session_factory() as s:
            rows = (await s.execute(
                select(ExportJob).where(ExportJob.status.in_(("pending", "running")))
            )).scalars().all()
            for job in rows:
                job.status = "failed"
                job.stage = "中断"
                job.error_message = "服务重启导致生成中断，请重新提交导出"
                job.finished_at = datetime.now()
            if rows:
                await s.commit()
        if rows:
            logger.warning("导出工单巡检：%s 条未完成工单标记为中断", len(rows))
        return len(rows)
    except Exception as e:  # noqa: BLE001
        logger.warning("导出工单巡检失败: %s", e)
        return 0
