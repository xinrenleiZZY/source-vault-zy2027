"""Local V1 file service with local-disk storage and PostgreSQL metadata."""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

pool: asyncpg.Pool | None = None
storage_root = Path(os.getenv("STORAGE_ROOT", "/data/objects"))


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec(
        "jsonb",
        encoder=json.dumps,
        decoder=json.loads,
        schema="pg_catalog",
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    global pool
    storage_root.mkdir(parents=True, exist_ok=True)
    pool = await asyncpg.create_pool(
        os.environ["DATABASE_URL"],
        min_size=1,
        max_size=8,
        init=_init_connection,
    )
    yield
    if pool:
        await pool.close()


app = FastAPI(title="Portal File Service", version="1.0.0", lifespan=lifespan)


async def _pool() -> asyncpg.Pool:
    if pool is None:
        raise HTTPException(503, "database pool unavailable")
    return pool


@app.get("/healthz")
async def healthz():
    try:
        p = await _pool()
        async with p.acquire() as conn:
            await conn.fetchval("SELECT 1")
        storage_ok = storage_root.is_dir() and os.access(storage_root, os.W_OK)
        if not storage_ok:
            raise RuntimeError("storage is not writable")
        return {
            "status": "ok",
            "service": "file-svc",
            "database": "ok",
            "storage_backend": os.getenv("STORAGE_BACKEND", "local"),
        }
    except Exception as exc:
        raise HTTPException(503, f"file service unavailable: {type(exc).__name__}") from exc


@app.post("/api/v1/file/files", status_code=201)
async def upload_file(
    file: UploadFile = File(...),
    folder_id: str | None = Form(None),
    owner_id: str | None = Form(None),
    owner_name: str | None = Form(None),
):
    file_id = uuid.uuid4()
    storage_key = f"{file_id.hex}"
    target = storage_root / storage_key
    digest = hashlib.sha256()
    size = 0

    try:
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
                out.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise

    p = await _pool()
    try:
        async with p.acquire() as conn:
            async with conn.transaction():
                if folder_id:
                    folder = await conn.fetchval(
                        "SELECT id FROM file_folder WHERE id=$1", folder_id
                    )
                    if folder is None:
                        raise HTTPException(400, "文件夹不存在")
                row = await conn.fetchrow(
                    """
                    INSERT INTO file_object
                        (id, folder_id, file_name, content_type, size_bytes,
                         storage_key, sha256, owner_id, owner_name)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                    RETURNING *
                    """,
                    file_id,
                    folder_id,
                    file.filename or storage_key,
                    file.content_type,
                    size,
                    storage_key,
                    digest.hexdigest(),
                    owner_id,
                    owner_name,
                )
                await conn.execute(
                    """
                    INSERT INTO file_version
                        (file_id, version_no, storage_key, size_bytes, sha256)
                    VALUES ($1,1,$2,$3,$4)
                    """,
                    file_id,
                    storage_key,
                    size,
                    digest.hexdigest(),
                )
                await conn.execute(
                    """
                    INSERT INTO file_quota (tenant_id, max_bytes, used_bytes)
                    VALUES (1, 10737418240, $1)
                    ON CONFLICT (tenant_id) DO UPDATE
                    SET used_bytes = file_quota.used_bytes + EXCLUDED.used_bytes,
                        updated_at = now()
                    """,
                    size,
                )
        return dict(row)
    except Exception:
        target.unlink(missing_ok=True)
        raise


@app.get("/api/v1/file/files")
async def list_files(
    owner_id: str | None = Query(None),
    folder_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=300),
):
    conditions = ["deleted_at IS NULL"]
    args: list[object] = []
    if owner_id:
        args.append(owner_id)
        conditions.append(f"owner_id=${len(args)}")
    if folder_id:
        args.append(folder_id)
        conditions.append(f"folder_id=${len(args)}")
    args.append(limit)
    rows = await (await _pool()).fetch(
        f"""
        SELECT * FROM file_object
        WHERE {' AND '.join(conditions)}
        ORDER BY created_at DESC LIMIT ${len(args)}
        """,
        *args,
    )
    return [dict(row) for row in rows]


@app.get("/api/v1/file/files/{file_id}")
async def file_metadata(file_id: str):
    row = await (await _pool()).fetchrow(
        "SELECT * FROM file_object WHERE id=$1 AND deleted_at IS NULL", file_id
    )
    if row is None:
        raise HTTPException(404, "文件不存在")
    return dict(row)


@app.get("/api/v1/file/files/{file_id}/download")
async def download_file(file_id: str):
    row = await (await _pool()).fetchrow(
        "SELECT * FROM file_object WHERE id=$1 AND deleted_at IS NULL", file_id
    )
    if row is None:
        raise HTTPException(404, "文件不存在")
    path = (storage_root / row["storage_key"]).resolve()
    if storage_root.resolve() not in path.parents or not path.is_file():
        raise HTTPException(404, "对象文件不存在")
    return FileResponse(
        path,
        media_type=row["content_type"] or "application/octet-stream",
        filename=row["file_name"],
    )


@app.delete("/api/v1/file/files/{file_id}")
async def delete_file(file_id: str):
    p = await _pool()
    async with p.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                UPDATE file_object
                SET deleted_at=now(), status='deleted'
                WHERE id=$1 AND deleted_at IS NULL
                RETURNING size_bytes, storage_key
                """,
                file_id,
            )
            if row is None:
                raise HTTPException(404, "文件不存在")
            await conn.execute(
                """
                UPDATE file_quota
                SET used_bytes=GREATEST(0, used_bytes-$1), updated_at=now()
                WHERE tenant_id=1
                """,
                row["size_bytes"],
            )
    path = storage_root / row["storage_key"]
    path.unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/v1/file/quota")
async def quota():
    row = await (await _pool()).fetchrow(
        "SELECT * FROM file_quota WHERE tenant_id=1"
    )
    return dict(row) if row else {"tenant_id": 1, "max_bytes": 0, "used_bytes": 0}
