from __future__ import annotations

import pytest

from app import config, message_center_service, message_center_store, rbac, store
from app.api import message_center as message_center_api


def _init_store(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()


def test_webim_message_normalization_has_stable_id_and_mapping():
    raw = {
        "sourceMessageId": "abc-123",
        "conversationCode": "conv#1",
        "msgType": 101,
        "selfState": 0,
        "status": 0,
        "sendTime": 1_798_600_000_000,
        "senderId": "supplier-1",
        "senderName": "供应商",
        "receiverId": "buyer-1",
        "receiverName": "采购员",
        "text": "65元一套",
        "imageUrl": "",
        "summary": "65元一套",
    }
    first = message_center_service.normalize_webim_message("no1", "conv#1", raw)
    second = message_center_service.normalize_webim_message("no1", "conv#1", raw)

    assert first["message_id"] == second["message_id"]
    assert first["message_id"].startswith("ais:no1:")
    assert first["role"] == "supplier"
    assert first["message_type"] == "text"
    assert first["sent_at"] == 1_798_600_000_000

    raw["selfState"] = 1
    raw["msgType"] = 102
    raw["imageUrl"] = "https://example.invalid/a.jpg"
    raw["text"] = ""
    image = message_center_service.normalize_webim_message("no1", "conv#1", raw)
    assert image["role"] == "buyer"
    assert image["message_type"] == "image"
    assert image["image_url"] == "https://example.invalid/a.jpg"


def test_supplier_card_direction_uses_sender_identity_not_self_state():
    raw = {
        "sourceMessageId": "card-1",
        "conversationCode": "conv#1",
        "msgType": 129,
        "selfState": 1,
        "sendTime": 1_798_600_000_000,
        "senderId": "supplier-target",
        "senderName": "神久户外用品",
        "text": "商家暂时没有回复",
        "ext": {
            "senderMainUserId": "supplier-uid",
            "senderNickName": "神久户外用品",
        },
    }
    context = {
        "self_ids": {"buyer-uid"},
        "self_names": {"playworld152:it"},
        "peer_names": {"神久户外用品"},
    }
    message = message_center_service.normalize_webim_message(
        "no1", "conv#1", raw, context,
    )
    assert message["role"] == "supplier"
    assert message["message_type"] == "card"


def test_authoritative_sdk_login_identity_overrides_self_state():
    raw = {
        "sourceMessageId": "card-auth-1",
        "conversationCode": "conv#1",
        "msgType": 129,
        "selfState": 1,
        "sendTime": 1_798_600_000_000,
        "senderName": "供应商",
        "loginIdentityAvailable": True,
        "senderMatchesLogin": False,
        "senderMainMatchesLogin": False,
    }
    assert message_center_service.normalize_webim_message(
        "no1", "conv#1", raw,
    )["role"] == "supplier"
    raw["senderMatchesLogin"] = True
    assert message_center_service.normalize_webim_message(
        "no1", "conv#1", raw,
    )["role"] == "buyer"
    raw.update({
        "senderMatchesLogin": False,
        "senderSameMaster": True,
        "senderName": "cnalichnplayworld152:pxs",
    })
    colleague = message_center_service.normalize_webim_message(
        "no1", "conv#1", raw,
    )
    assert colleague["role"] == "buyer"
    assert colleague["sender_name"] == "playworld152:pxs"


def test_image_link_and_card_content_are_normalized():
    image = message_center_service.normalize_webim_message(
        "no1",
        "conv#1",
        {
            "sourceMessageId": "image-1",
            "msgType": 102,
            "selfState": 0,
            "sendTime": 1_798_600_000_000,
            "imageUrl": "https://example.invalid/image.jpg",
            "text": "",
        },
    )
    assert image["image_url"] == "https://example.invalid/image.jpg"

    link = message_center_service.normalize_webim_message(
        "no1",
        "conv#1",
        {
            "sourceMessageId": "link-1",
            "msgType": 101,
            "selfState": 0,
            "sendTime": 1_798_600_000_000,
            "text": "商品链接 https://detail.1688.com/offer/123.html",
        },
    )
    assert link["link_url"] == "https://detail.1688.com/offer/123.html"

    import json

    card = message_center_service.normalize_webim_message(
        "no1",
        "conv#1",
        {
            "sourceMessageId": "card-1",
            "msgType": 129,
            "selfState": 0,
            "sendTime": 1_798_600_000_000,
            "summary": "[卡片消息]",
            "text": "[卡片消息]",
            "ext": {
                "dynamic_msg_content": json.dumps([{
                    "templateData": {
                        "listData": [{
                            "type": "richText",
                            "content": "正在浏览的商品",
                            "imageUrl": "https://example.invalid/card.jpg",
                        }],
                        "updateJumpUrl": "https://detail.1688.com/offer/123.html",
                    }
                }], ensure_ascii=False),
            },
        },
    )
    assert card["message_type"] == "card"
    assert "正在浏览的商品" in card["text_content"]
    assert card["image_url"] == "https://example.invalid/card.jpg"
    assert card["link_url"] == "https://detail.1688.com/offer/123.html"


def test_conversations_messages_local_read_and_manual_reply(monkeypatch, tmp_path):
    _init_store(monkeypatch, tmp_path)
    account = "no1"
    conv_key = "conv#1"
    raw_conversation = {
        "conversationCode": conv_key,
        "name": "测试供应商",
        "peer": "test_peer",
        "selfName": "采购账号",
        "unreadCount": 2,
        "lastMessage": {
            "sourceMessageId": "m-1",
            "conversationCode": conv_key,
            "msgType": 101,
            "selfState": 0,
            "sendTime": 1_798_600_000_000,
            "senderName": "测试供应商",
            "text": "你好",
            "imageUrl": "",
        },
        "raw": {},
    }
    conversation = message_center_service.normalize_conversation(
        account, raw_conversation,
    )
    message_center_store.upsert_conversations(account, [conversation])
    # Simulate a summary timestamp newer than the locally available message
    # page. Clicking the conversation must still clear the unread badge.
    conversation["last_message_at"] = 1_798_600_002_000
    message_center_store.upsert_conversations(account, [conversation])

    raw_message = raw_conversation["lastMessage"]
    message = message_center_service.normalize_webim_message(
        account, conv_key, raw_message,
    )
    assert message_center_store.upsert_message(account, message)["action"] == "inserted"
    assert message_center_store.upsert_message(account, message)["action"] == "updated"

    rows = message_center_store.list_conversations(account_id=account)
    assert rows[0]["unread_count"] == 2
    assert rows[0]["conv_name"] == "测试供应商"

    message_center_store.mark_read(account, conv_key, message["message_id"])
    rows = message_center_store.list_conversations(account_id=account)
    assert rows[0]["unread_count"] == 0

    message_center_store.set_manual_takeover(
        account, conv_key, enabled=True, username="buyer",
    )
    assert conv_key in message_center_store.manual_takeover_keys(account)

    pending, created = message_center_service.create_pending_manual_reply(
        account_id=account,
        conv_key=conv_key,
        conv_name="测试供应商",
        text="稍等，我确认一下",
        username="buyer",
        display_name="采购员",
        client_request_id="req-1",
        campaign_id=25,
    )
    assert created
    assert pending["send_status"] == "pending"
    duplicate, created_again = message_center_service.create_pending_manual_reply(
        account_id=account,
        conv_key=conv_key,
        conv_name="测试供应商",
        text="稍等，我确认一下",
        username="buyer",
        display_name="采购员",
        client_request_id="req-1",
        campaign_id=25,
    )
    assert not created_again
    assert duplicate["message_id"] == pending["message_id"]

    message_center_store.mark_message_status(
        account,
        pending["message_id"],
        status="sent",
        result={"send": {"ok": True}},
    )
    message_center_service.enqueue_manual_reply_dsh(
        account_id=account,
        conv_key=conv_key,
        message_id=pending["message_id"],
        campaign_id=25,
    )
    due = message_center_store.due_outbox()
    assert due and due[0]["id"] == f"dsh:{pending['message_id']}"
    assert due[0]["campaign_id"] == 25


def test_message_center_rbac_reuses_existing_permissions():
    assert rbac.permission_for_request(
        "GET", "/api/message-center/conversations",
    ) == "ais:customer:read"
    assert rbac.permission_for_request(
        "GET", "/api/message-center/events",
    ) == "ais:customer:read"
    assert rbac.permission_for_request(
        "POST", "/api/message-center/replies",
    ) == "ais:task:execute"


@pytest.mark.asyncio
async def test_manual_reply_api_queues_account_scoped_job(monkeypatch, tmp_path):
    _init_store(monkeypatch, tmp_path)
    account = "no1"
    conv_key = "conv#api"
    raw_conversation = {
        "conversationCode": conv_key,
        "name": "接口测试供应商",
        "peer": "peer",
        "unreadCount": 1,
        "lastMessage": {
            "sourceMessageId": "m-api",
            "msgType": 101,
            "selfState": 0,
            "sendTime": 1_798_600_100_000,
            "text": "请报价",
        },
    }
    message_center_store.upsert_conversations(
        account,
        [message_center_service.normalize_conversation(account, raw_conversation)],
    )
    submitted = {}

    async def fake_submit(job_type, payload, created_by, **kwargs):
        submitted.update({
            "type": job_type,
            "payload": payload,
            "created_by": created_by,
            **kwargs,
        })
        return {"id": "job-mc-1", "status": "queued"}

    monkeypatch.setattr(message_center_api.queue, "submit", fake_submit)
    monkeypatch.setattr(
        message_center_service,
        "candidate_campaign_id",
        lambda *_args, **_kwargs: 0,
    )
    user = {"username": "buyer", "display_name": "采购员", "_portal_permissions": ["*"]}
    result = await message_center_api.manual_reply(
        message_center_api.ManualReplyBody(
            account_id=account,
            conv_key=conv_key,
            text="好的，稍等",
            client_request_id="request-1",
        ),
        user=user,
    )

    assert submitted["type"] == "send.text"
    assert submitted["account_id"] == account
    assert submitted["priority"] == 0
    assert submitted["payload"]["_messageCenterMessageId"] == result["message"]["message_id"]
    assert result["message"]["send_status"] == "pending"
    assert result["job"]["id"] == "job-mc-1"

