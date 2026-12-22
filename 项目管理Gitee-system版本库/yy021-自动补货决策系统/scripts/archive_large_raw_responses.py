"""Move all api_raw_responses bodies to NAS-backed JSON files.

Only updates api_raw_responses. Every stored response body is written locally
as uncompressed JSON first; the host NAS sync task moves it afterwards.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select

from app.database import async_session_factory
from app.models.api_raw import ApiRawResponse
from app.services.raw_store import (
    DEFAULT_ARCHIVE_ROOT,
    _archive_path,
    _content_hash,
    _json_bytes,
    _nas_archive_path,
)


async def archive_batch(min_bytes: int, limit: int, dry_run: bool) -> dict:
    result = {"selected": 0, "matching_total": 0, "archived": 0, "written_files": 0}
    async with async_session_factory() as session:
        if dry_run:
            result["matching_total"] = int((await session.execute(
                select(func.count())
                .select_from(ApiRawResponse)
                .where(
                    ApiRawResponse.response_raw.isnot(None),
                    func.pg_column_size(ApiRawResponse.response_raw) > min_bytes,
                )
            )).scalar() or 0)
            return result

        ids = (await session.execute(
            select(ApiRawResponse.id)
            .where(
                ApiRawResponse.response_raw.isnot(None),
                func.pg_column_size(ApiRawResponse.response_raw) > min_bytes,
            )
            .order_by(ApiRawResponse.id)
            .limit(limit)
        )).scalars().all()
        result["selected"] = len(ids)
        result["matching_total"] = len(ids)
        if not ids:
            return result

        for index, row_id in enumerate(ids, start=1):
            row = (await session.execute(
                select(ApiRawResponse).where(ApiRawResponse.id == row_id)
            )).scalar_one()
            body = row.response_raw
            body_bytes = _json_bytes(body)
            content_hash = _content_hash(
                row.source,
                row.request_url,
                row.request_method,
                row.request_params,
                body_bytes,
            )
            fetch_day = row.fetch_date or date.today()
            relative_path = _archive_path(row.source, fetch_day, content_hash)
            target = os.path.join(DEFAULT_ARCHIVE_ROOT, *relative_path.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if not os.path.exists(target):
                temporary = f"{target}.{row.id}.tmp"
                with open(temporary, "wb") as handle:
                    handle.write(body_bytes)
                os.replace(temporary, target)
                result["written_files"] += 1

            row.response_raw = None
            row.archive_path = _nas_archive_path(relative_path)
            row.body_bytes = len(body_bytes)
            row.content_hash = content_hash
            row.is_truncated = True
            result["archived"] += 1
            if index % 50 == 0:
                await session.commit()
                session.expunge_all()

        await session.commit()
    return result


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Archive api_raw_responses bodies as uncompressed JSON"
    )
    parser.add_argument("--min-kb", type=int, default=0)
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    result = await archive_batch(
        min_bytes=max(0, args.min_kb) * 1024,
        limit=max(1, args.limit),
        dry_run=args.dry_run,
    )
    print(json.dumps(
        {
            **result,
            "min_bytes": max(0, args.min_kb) * 1024,
            "dry_run": args.dry_run,
            "local_archive_root": DEFAULT_ARCHIVE_ROOT,
        },
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
