"""账号级站内通知的持久化与账号隔离。"""

import asyncio
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.main import app
from app.models.account_notification import AccountNotification
from app.security import make_service_token

SECRET = "notification-test-secret-with-enough-length"


def test_notification_lifecycle_and_account_isolation(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", SECRET, raising=False)
    owner = f"pytest-notification-{uuid4().hex}"
    other = f"pytest-notification-other-{uuid4().hex}"
    headers = {
        "Authorization": f"Bearer {make_service_token(owner, scopes=('notifications:write',))}"
    }
    other_headers = {
        "Authorization": f"Bearer {make_service_token(other, scopes=('notifications:write',))}"
    }
    item_id = f"notice:{uuid4().hex}"
    unread_id = f"notice-unread:{uuid4().hex}"

    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/notifications/upsert",
                headers=headers,
                json={
                    "id": item_id,
                    "title": "测试通知",
                    "description": "只属于当前账号",
                    "type": "warning",
                },
            )
            assert created.status_code == 200
            assert created.json()["item"]["read"] is False
            client.post(
                "/api/v1/notifications/upsert",
                headers=headers,
                json={"id": unread_id, "title": "保留的未读通知", "type": "info"},
            )

            own = client.get("/api/v1/notifications", headers=headers).json()
            assert any(item["id"] == item_id for item in own["items"])

            other_items = client.get(
                "/api/v1/notifications",
                headers=other_headers,
            ).json()["items"]
            assert all(item["id"] != item_id for item in other_items)

            marked = client.post(
                f"/api/v1/notifications/{item_id}/read",
                headers=headers,
                json={"read": True},
            )
            assert marked.status_code == 200
            acknowledged = client.post(
                f"/api/v1/notifications/{item_id}/acknowledge",
                headers=headers,
                json={},
            )
            assert acknowledged.status_code == 200

            refreshed = client.get("/api/v1/notifications", headers=headers).json()
            target = next(item for item in refreshed["items"] if item["id"] == item_id)
            assert target["read"] is True
            assert target["acknowledged"] is True

            cleared = client.delete("/api/v1/notifications/read", headers=headers)
            assert cleared.status_code == 200
            assert cleared.json()["deleted"] == 1

            after_clear = client.get("/api/v1/notifications", headers=headers).json()
            assert all(item["id"] != item_id for item in after_clear["items"])
            assert any(item["id"] == unread_id for item in after_clear["items"])
    finally:
        async def cleanup():
            cleanup_engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
            cleanup_session = async_sessionmaker(cleanup_engine, expire_on_commit=False)
            async with cleanup_session() as session:
                await session.execute(
                    delete(AccountNotification).where(
                        AccountNotification.username.in_((owner, other))
                    )
                )
                await session.commit()
            await cleanup_engine.dispose()

        asyncio.run(cleanup())
