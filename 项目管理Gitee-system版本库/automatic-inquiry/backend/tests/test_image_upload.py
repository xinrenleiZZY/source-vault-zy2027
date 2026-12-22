import asyncio
from io import BytesIO

import pytest
from fastapi import BackgroundTasks, HTTPException
from starlette.datastructures import UploadFile

from app import config, rbac, store
from app.api import library


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    monkeypatch.setattr(config, "IMAGE_DIR", tmp_path / "images")
    store.init_db()
    monkeypatch.setattr(rbac, "has_all_data_scope", lambda _user: True)


def test_upload_is_incremental_and_duplicate_is_idempotent(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    calls = []

    async def fake_call(cmd, args, timeout=None):
        calls.append((cmd, args, timeout))
        return {"added": 0, "total": 1}

    monkeypatch.setattr(library.bridge, "call", fake_call)
    user = {"username": "admin", "display_name": "管理员"}
    first = asyncio.run(library.upload_image(
        BackgroundTasks(),
        UploadFile(file=BytesIO(b"same-image-bytes"), filename="a.png"),
        user,
    ))
    second = asyncio.run(library.upload_image(
        BackgroundTasks(),
        UploadFile(file=BytesIO(b"same-image-bytes"), filename="a.png"),
        user,
    ))

    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert (config.IMAGE_DIR / "a.png").read_bytes() == b"same-image-bytes"
    assert [item[0] for item in calls] == [
        "library.images.upsert", "library.images.upsert",
    ]


def test_upload_rejects_file_over_limit_before_replacing_existing(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(library, "MAX_IMAGE_BYTES", 3)
    (config.IMAGE_DIR).mkdir(parents=True, exist_ok=True)
    (config.IMAGE_DIR / "a.png").write_bytes(b"old")

    async def fake_call(cmd, args, timeout=None):
        raise AssertionError("oversize file must not be indexed")

    monkeypatch.setattr(library.bridge, "call", fake_call)
    with pytest.raises(HTTPException) as error:
        asyncio.run(library.upload_image(
            BackgroundTasks(),
            UploadFile(file=BytesIO(b"new-data"), filename="a.png"),
            {"username": "admin", "display_name": "管理员"},
        ))
    assert error.value.status_code == 413
    assert (config.IMAGE_DIR / "a.png").read_bytes() == b"old"
