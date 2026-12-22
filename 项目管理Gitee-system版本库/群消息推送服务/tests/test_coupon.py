"""Coupon 服务的参数解析、模板与发送链路测试。"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.feishu as feishu
from app import db
from app.schemas import CouponSendRequest


PEOPLE = [
    ["Easyplay子账号", "运营-何紫欣", "Easyplay"],
    ["Jollylife2", "运营-李柳娟", "JollylifeDirect"],
    ["beibing  new", "运营-李柳娟", "BeVeryGood"],
    ["吕戴新公司Tks Brother", "运营-李柳娟", "TksBrother"],
    ["Youngher LuckSea2", "运营-赵玉筠", "Youngher"],
    ["FlySince2", "运营-赵玉筠", "FlySince"],
    ["刘建峰new", "运营-许心月", "Climber2021"],
    ["光华Bright Brilliance Store", "运营-许心月", "BrightBrillianceStore"],
    ["Jilmart90shine2", "运营-吴君怡", "Jilmart"],
    ["NoveltyDream2", "运营-吴君怡", "NoveltyDream"],
    ["HappyBuddy2", "运营-吴君怡", "HappyBuddy"],
    ["SeaGoodbye2", "运营-李玉怡", "SeaGoodbye"],
    ["Play Novelty吕本勋0707", "运营-李玉怡", "PlayNovelty"],
    ["舒逢威new", "运营-李永琪", "FinalWinner"],
    ["Geefuun2", "运营-李永琪", "Geefuun"],
]

FAILED = [
    "['Easyplay子账号', '运营-何紫欣', 'Easyplay']",
    "['Jollylife2', '运营-李柳娟', 'JollylifeDirect']",
]


class _Resp:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def json(self) -> dict[str, Any]:
        return self._payload


def fake_post_success(url: str, **kwargs: Any) -> _Resp:
    if url.endswith("/auth/v3/tenant_access_token/internal"):
        return _Resp({"code": 0, "tenant_access_token": "tok", "expire": 7200})
    return _Resp({"code": 0, "data": {"message_id": "om_coupon"}})


def test_coupon_schema_extracts_operator_and_store_names() -> None:
    req = CouponSendRequest(personnel=PEOPLE, warning_stores=FAILED)
    assert req.personnel == [
        "运营-何紫欣",
        "运营-李柳娟",
        "运营-赵玉筠",
        "运营-许心月",
        "运营-吴君怡",
        "运营-李玉怡",
        "运营-李永琪",
    ]
    assert req.warning_stores == ["Easyplay子账号", "Jollylife2"]


def test_coupon_empty_failure_stores_is_success_message(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/services/coupon-monitor/preview",
        json={"personnel": PEOPLE, "warning_stores": []},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["personnel"]
    assert data["warning_stores"] == []
    assert "⭐失败店铺已重跑" not in data["message_preview"]
    card = json.loads(data["content"])
    assert card["zh_cn"]["title"] == "=🌸=亚马逊 Coupon 预算监控与过期提醒=🌸="
    ats = [
        item["user_id"]
        for row in card["zh_cn"]["content"]
        for item in row
        if item.get("tag") == "at"
    ]
    assert ats == [
        "on_he",
        "on_liliujuan",
        "on_zhao",
        "on_xu",
        "on_wu",
        "on_liyuyi",
        "on_liyongqi",
    ]


def test_coupon_failed_store_message_appends_original_store_names(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/services/coupon-monitor/preview",
        json={"personnel": PEOPLE, "warning_stores": FAILED},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["warning_stores"] == ["Easyplay子账号", "Jollylife2"]
    preview = data["message_preview"]
    assert "⭐失败店铺已重跑，请阅读飞书表格新加数据✅" in preview
    assert "上一轮失败店铺如下：【Easyplay子账号】 【Jollylife2】" in preview
    post = json.loads(data["content"])
    all_text = " ".join(
        item.get("text", "")
        for row in post["zh_cn"]["content"]
        for item in row
    )
    assert "上一轮失败店铺如下：【Easyplay子账号】 【Jollylife2】" in all_text


@pytest.mark.parametrize(
    ("mode", "msg_type"),
    [("post", "post"), ("post_md", "post"), ("card", "interactive"), ("text", "text")],
)
def test_coupon_supports_all_message_modes(
    client: TestClient, mode: str, msg_type: str
) -> None:
    resp = client.post(
        "/api/v1/services/coupon-monitor/preview",
        json={
            "personnel": PEOPLE,
            "warning_stores": FAILED,
            "mode": mode,
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["mode"] == mode
    assert data["msg_type"] == msg_type
    assert data["message_preview"]


def test_coupon_card_uses_union_id_person_components(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/services/coupon-monitor/preview",
        json={"personnel": PEOPLE, "warning_stores": [], "mode": "card"},
    )
    card = json.loads(resp.json()["data"]["content"])
    assert card["header"]["template"] == "blue"
    rendered = json.dumps(card, ensure_ascii=False)
    assert "<person id='on_he'" in rendered
    assert "https://acn2rcrjqm27.feishu.cn/base/" in rendered


def test_coupon_send_records_its_own_service_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(feishu.requests, "post", fake_post_success)
    resp = client.post(
        "/api/v1/services/coupon-monitor/send",
        json={"personnel": PEOPLE, "warning_stores": []},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "sent"
    row = db.fetchone(
        "SELECT service_key, status FROM send_batches ORDER BY id DESC LIMIT 1"
    )
    assert row["service_key"] == "coupon-monitor"
    assert row["status"] == "sent"


def test_coupon_send_honors_card_mode(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(feishu.requests, "post", fake_post_success)
    resp = client.post(
        "/api/v1/services/coupon-monitor/send",
        json={"personnel": PEOPLE, "warning_stores": [], "mode": "card"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"]["mode"] == "card"
    assert body["data"]["msg_type"] == "interactive"
    row = db.fetchone(
        "SELECT mode, status FROM send_batches ORDER BY id DESC LIMIT 1"
    )
    assert row["mode"] == "card"
    assert row["status"] == "sent"


def test_coupon_rejects_unknown_robot_person(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/services/coupon-monitor/preview",
        json={"personnel": ["运营-不存在"], "warning_stores": []},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 1
    assert "未找到" in body["message"]


def test_coupon_accepts_literal_glv_parameter_names(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/services/coupon-monitor/preview",
        json={
            "glv['当前店铺_pro']": PEOPLE,
            "glv['FailureShop']": FAILED,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["code"] == 0
