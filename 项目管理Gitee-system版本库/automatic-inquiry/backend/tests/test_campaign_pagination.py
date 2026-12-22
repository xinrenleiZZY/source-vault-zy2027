import pytest

from app import config, store
from app.api import campaigns as campaigns_api


@pytest.mark.asyncio
async def test_campaign_api_paginates_after_server_filters(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    rows = [
        {"id": 1, "name": "纸杯 A", "status": "running", "stage": "collecting"},
        {"id": 2, "name": "纸杯 B", "status": "running", "stage": "collecting"},
        {"id": 3, "name": "鼠标垫", "status": "paused", "stage": "contacted"},
    ]
    monkeypatch.setattr(
        campaigns_api.repo, "list_campaigns",
        lambda *_args, **_kwargs: [dict(row) for row in rows],
    )
    monkeypatch.setattr(
        campaigns_api.repo, "phrase_library_db", lambda: [],
    )

    data = await campaigns_api.list_campaigns(
        page=2,
        page_size=1,
        keyword="纸杯",
        status="running",
        user={"username": "tester"},
    )

    assert data["total"] == 2
    assert data["page"] == 2
    assert data["page_size"] == 1
    assert [item["id"] for item in data["items"]] == [2]
