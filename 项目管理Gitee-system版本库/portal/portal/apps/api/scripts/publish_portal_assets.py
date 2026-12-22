"""Publish portal branding and optionally migrate local avatars to Zenith OSS."""
from __future__ import annotations

import argparse
import asyncio
import json
import mimetypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.services.object_storage import (
    ObjectStorageError,
    get_object_storage_settings,
    upload_object,
)

DEFAULT_SOURCE_DIR = Path(
    "/data/2026ZZY/应用门户系统/saas_jx_system/portal-web/public"
)
BRAND_FILES = (
    "hzx-01.png",
    "hzx-01-384.webp",
    "hzx-01-256.webp",
    "hzx.png",
    "hzx-logo.png",
)
AVATAR_DIR = Path("/app/static/avatars")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--migrate-avatars", action="store_true")
    args = parser.parse_args()

    settings = get_object_storage_settings()
    if not settings.write_enabled:
        raise SystemExit("ZOSS_ACCESS_KEY / ZOSS_SECRET_KEY 未配置，无法上传对象")

    uploaded: list[dict[str, str]] = []
    for filename in BRAND_FILES:
        source = args.source_dir / filename
        if not source.is_file():
            continue
        content = source.read_bytes()
        result = await upload_object(
            key=f"portal/branding/{filename}",
            content=content,
            content_type=(
                mimetypes.guess_type(filename)[0] or "application/octet-stream"
            ),
            filename=filename,
            metadata={"source": "portal-branding"},
        )
        uploaded.append({"file": filename, **result})

    migrated_avatars = 0
    if args.migrate_avatars and AVATAR_DIR.is_dir():
        async with AsyncSessionLocal() as db:
            for source in sorted(AVATAR_DIR.iterdir()):
                if not source.is_file():
                    continue
                old_path = f"/static/avatars/{source.name}"
                key = f"{settings.avatar_prefix}/legacy/{source.name}"
                result = await upload_object(
                    key=key,
                    content=source.read_bytes(),
                    content_type=(
                        mimetypes.guess_type(source.name)[0]
                        or "application/octet-stream"
                    ),
                    filename=source.name,
                    metadata={"source": "portal-avatar-migration"},
                )
                await db.execute(
                    text(
                        "UPDATE iam_user SET avatar_url=:new_url "
                        "WHERE avatar_url=:old_url"
                    ),
                    {"new_url": result["url"], "old_url": old_path},
                )
                await db.execute(
                    text(
                        "UPDATE users SET avatar_url=:new_url "
                        "WHERE avatar_url=:old_url"
                    ),
                    {"new_url": result["url"], "old_url": old_path},
                )
                migrated_avatars += 1
            await db.commit()

    print(
        json.dumps(
            {
                "branding": uploaded,
                "migrated_avatars": migrated_avatars,
                "public_branding_url": (
                    f"{settings.public_base_url}/f/{settings.bucket}/"
                    f"{settings.branding_object}"
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except ObjectStorageError as exc:
        raise SystemExit(str(exc)) from exc
