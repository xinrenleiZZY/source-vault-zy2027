"""机器人、服务与机器人维度人员配置测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_catalog_seeds_two_services_and_robot_personnel(client: TestClient) -> None:
    resp = client.get("/api/ui/config")
    assert resp.status_code == 200
    data = resp.json()["data"]
    keys = {item["service_key"] for item in data["services"]}
    assert {"shop-performance", "coupon-monitor"} <= keys
    assert data["robots"]
    assert data["app_name"] == "群消息推送服务"


def test_robot_crud_never_returns_secret(client: TestClient) -> None:
    create = client.post(
        "/api/ui/robots",
        json={
            "name": "测试机器人",
            "app_id": "cli_test_robot",
            "app_secret": "super-secret",
            "channel": "app",
        },
    )
    assert create.status_code == 200
    body = create.json()
    assert "super-secret" not in create.text
    assert body["data"]["has_app_secret"] is True
    robot_id = body["data"]["id"]

    people = client.post(
        f"/api/ui/robots/{robot_id}/personnel",
        json={
            "name": "运营B班-测试",
            "user_id": "on_test",
            "aliases": ["运营-测试"],
        },
    )
    assert people.status_code == 200
    assert people.json()["data"]["aliases"] == ["运营-测试"]

    imported = client.post(
        f"/api/ui/robots/{robot_id}/personnel/import",
        json={
            "运营B班-测试": "on_test_updated",
            "新导入人员": "on_imported",
        },
    )
    assert imported.status_code == 200
    assert imported.json()["data"] == {"created": 1, "updated": 1, "total": 2}
    imported_people = client.get(
        f"/api/ui/robots/{robot_id}/personnel"
    ).json()["data"]["items"]
    ids = {item["name"]: item["user_id"] for item in imported_people}
    assert ids["运营B班-测试"] == "on_test_updated"
    assert ids["新导入人员"] == "on_imported"

    updated = client.put(
        f"/api/ui/robots/{robot_id}",
        json={"name": "测试机器人-改名"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "测试机器人-改名"

    deleted = client.delete(f"/api/ui/robots/{robot_id}")
    assert deleted.status_code == 200


def test_service_accepts_custom_bot_and_groups(client: TestClient) -> None:
    original = client.get("/api/ui/services").json()["data"]["items"]
    coupon = next(item for item in original if item["service_key"] == "coupon-monitor")
    robot_id = coupon["bot_id"]
    payload = {
        "name": coupon["name"],
        "bot_id": robot_id,
        "default_chat_id": "oc_custom_group",
        "groups": [{"name": "自定义群", "chat_id": "oc_custom_group"}],
        "config": coupon["config"],
        "enabled": True,
    }
    try:
        resp = client.put("/api/ui/services/coupon-monitor", json=payload)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["default_chat_id"] == "oc_custom_group"
        assert data["groups"] == [
            {"name": "自定义群", "chat_id": "oc_custom_group"}
        ]
    finally:
        restore = {
            "name": coupon["name"],
            "bot_id": coupon["bot_id"],
            "default_chat_id": coupon["default_chat_id"],
            "groups": coupon["groups"],
            "config": coupon["config"],
            "enabled": coupon["enabled"],
        }
        client.put("/api/ui/services/coupon-monitor", json=restore)
