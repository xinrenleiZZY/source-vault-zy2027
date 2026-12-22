"""api_raw_responses 分级保留、JSON 归档与清理。

本模块只读写 api_raw_responses，不修改任何业务表。
"""

from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.api_raw import ApiRawResponse

logger = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_ARCHIVE_DIR = os.environ.get(
    "API_RAW_ARCHIVE_DIR",
    os.path.join(ROOT, "_archive"),
)
DEFAULT_RETENTION_DAYS = 90
BATCH = 100

# 按抓取原因分级；现有历史行由迁移标记为 legacy。
CAPTURE_RETENTION_DAYS = {
    "failure": 180,
    "schema_anomaly": 180,
    "success_sample": 30,
    "success_full": 30,
    "success_metadata": 7,
    "legacy": 90,
}

_FIELDS = (
    "id",
    "source",
    "asin",
    "request_url",
    "request_method",
    "request_params",
    "response_raw",
    "status_code",
    "error",
    "capture_reason",
    "body_bytes",
    "content_hash",
    "archive_path",
    "is_truncated",
    "fetch_date",
    "created_at",
)


async def stats() -> dict:
    """当前表体量与抓取原因分布。"""
    async with async_session_factory() as session:
        rows = (await session.execute(
            select(func.count()).select_from(ApiRawResponse)
        )).scalar() or 0
        oldest = (await session.execute(
            select(func.min(ApiRawResponse.fetch_date))
        )).scalar()
        newest = (await session.execute(
            select(func.max(ApiRawResponse.fetch_date))
        )).scalar()
        size = (await session.execute(
            text("select pg_total_relation_size('api_raw_responses')")
        )).scalar()
        reasons = (await session.execute(
            select(
                ApiRawResponse.capture_reason,
                func.count(),
                func.coalesce(func.sum(ApiRawResponse.body_bytes), 0),
            )
            .group_by(ApiRawResponse.capture_reason)
            .order_by(func.count().desc())
        )).all()
    return {
        "rows": int(rows),
        "oldest_fetch_date": oldest.isoformat() if oldest else None,
        "newest_fetch_date": newest.isoformat() if newest else None,
        "table_bytes": int(size or 0),
        "table_mb": round(int(size or 0) / 1024 / 1024, 1),
        "by_reason": [
            {"reason": reason, "rows": int(count), "body_bytes": int(body_bytes or 0)}
            for reason, count, body_bytes in reasons
        ],
    }


def _row_payload(row: ApiRawResponse) -> dict:
    return {
        key: getattr(row, key)
        for key in _FIELDS
    }


async def _archive_and_delete(
    session: AsyncSession,
    *,
    condition,
    candidate_rows: int,
    archive_dir: str | None,
    archive_name: str,
    dry_run: bool,
    batch: int,
) -> dict:
    result = {
        "candidate_rows": int(candidate_rows),
        "archived_rows": 0,
        "deleted_rows": 0,
        "archive_file": None,
    }
    if dry_run or candidate_rows == 0:
        return result

    if archive_dir:
        os.makedirs(archive_dir, exist_ok=True)
        path = os.path.join(
            archive_dir,
            f"{archive_name}_{datetime.now():%Y%m%d_%H%M%S}.jsonl",
        )
        temporary_path = f"{path}.tmp"
        result["archive_file"] = path
        last_id = 0
        try:
            with open(
                temporary_path,
                "w",
                encoding="utf-8",
            ) as handle:
                while True:
                    rows = (await session.execute(
                        select(ApiRawResponse)
                        .where(condition, ApiRawResponse.id > last_id)
                        .order_by(ApiRawResponse.id)
                        .limit(batch)
                    )).scalars().all()
                    if not rows:
                        break
                    for row in rows:
                        handle.write(
                            json.dumps(
                                _row_payload(row),
                                ensure_ascii=False,
                                default=str,
                            )
                            + "\n"
                        )
                    result["archived_rows"] += len(rows)
                    last_id = rows[-1].id
                    logger.info(
                        "归档批次完成: %s rows=%s last_id=%s",
                        archive_name,
                        result["archived_rows"],
                        last_id,
                    )

            # Only delete after the JSONL archive has been fully closed.
            os.replace(temporary_path, path)
            with open(path, "r", encoding="utf-8") as verify:
                json.loads(verify.readline())
        except Exception:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)
            raise
        deleted = await session.execute(delete(ApiRawResponse).where(condition))
        await session.commit()
        result["deleted_rows"] = int(deleted.rowcount or 0)
        return result

    deleted = await session.execute(delete(ApiRawResponse).where(condition))
    await session.commit()
    result["deleted_rows"] = int(deleted.rowcount or 0)
    return result


async def archive_and_purge(
    days: int = DEFAULT_RETENTION_DAYS,
    archive_dir: str | None = None,
    dry_run: bool = True,
    batch: int = BATCH,
) -> dict:
    """兼容原入口：所有抓取原因统一按一个天数保留。"""
    cutoff = date.today() - timedelta(days=max(0, int(days)))
    async with async_session_factory() as session:
        candidate_rows = int((await session.execute(
            select(func.count())
            .select_from(ApiRawResponse)
            .where(ApiRawResponse.fetch_date < cutoff)
        )).scalar() or 0)
        result = await _archive_and_delete(
            session,
            condition=ApiRawResponse.fetch_date < cutoff,
            candidate_rows=candidate_rows,
            archive_dir=archive_dir,
            archive_name=f"api_raw_responses_{cutoff.isoformat()}",
            dry_run=dry_run,
            batch=batch,
        )
    output = {
        "cutoff": cutoff.isoformat(),
        "days": days,
        "dry_run": dry_run,
        **result,
    }
    logger.info("api_raw_responses 统一保留治理完成: %s", output)
    return output


async def policy_archive_and_purge(
    archive_dir: str | None = None,
    dry_run: bool = True,
    batch: int = BATCH,
) -> dict:
    """按 capture_reason 分级归档和删除；只操作 api_raw_responses。"""
    results = []
    async with async_session_factory() as session:
        for reason, days in CAPTURE_RETENTION_DAYS.items():
            cutoff = date.today() - timedelta(days=max(0, int(days)))
            condition = (
                (ApiRawResponse.capture_reason == reason)
                & (ApiRawResponse.fetch_date < cutoff)
            )
            candidates = int((await session.execute(
                select(func.count())
                .select_from(ApiRawResponse)
                .where(condition)
            )).scalar() or 0)
            item = await _archive_and_delete(
                session,
                condition=condition,
                candidate_rows=candidates,
                archive_dir=archive_dir,
                archive_name=f"api_raw_{reason}_{cutoff.isoformat()}",
                dry_run=dry_run,
                batch=batch,
            )
            results.append({
                "reason": reason,
                "days": days,
                "cutoff": cutoff.isoformat(),
                "dry_run": dry_run,
                **item,
            })
    output = {
        "dry_run": dry_run,
        "policies": results,
        "candidate_rows": sum(item["candidate_rows"] for item in results),
        "archived_rows": sum(item["archived_rows"] for item in results),
        "deleted_rows": sum(item["deleted_rows"] for item in results),
    }
    logger.info("api_raw_responses 分级保留治理完成: %s", output)
    return output
