import asyncio

from app import config, feishu_delivery, store


def _setup_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()


def test_transient_file_failure_retries_only_missing_part(tmp_path, monkeypatch):
    _setup_db(tmp_path, monkeypatch)
    calls = []

    async def fake_push(campaign_id, chat_id="", send_file=True, app_id="",
                        send_card=True):
        calls.append({
            "send_card": send_card,
            "send_file": send_file,
            "chat_id": chat_id,
            "app_id": app_id,
        })
        if len(calls) == 1:
            return {
                "ok": False,
                "card_sent": True,
                "file_sent": False,
                "error": "飞书网络异常",
                "retryable": True,
                "provider_code": "network_error",
            }
        return {
            "ok": True,
            "card_sent": True,
            "file_sent": True,
            "error": "",
            "retryable": False,
            "provider_code": "0",
        }

    monkeypatch.setattr(
        feishu_delivery, "push_price_report_to_feishu", fake_push,
    )
    row = feishu_delivery.enqueue_report(
        42, chat_id="oc_group", app_id="cli_app", send_file=True,
    )
    first = asyncio.run(feishu_delivery.deliver_now(row["id"]))
    assert first["status"] == "retry"
    assert first["card_sent"] is True
    assert first["file_sent"] is False
    assert calls[0]["send_card"] is True and calls[0]["send_file"] is True

    # 模拟退避时间到期；第二次只补发失败的文件，不向群里重复发卡片。
    store.finish_feishu_delivery(
        row["id"], status="retry", card_sent=True, file_sent=False,
        result=first["result"], retryable=True, next_attempt_at=0,
    )
    second = asyncio.run(feishu_delivery.deliver_now(row["id"]))
    assert second["status"] == "success"
    assert calls[1]["send_card"] is False and calls[1]["send_file"] is True
    assert second["attempts"] == 2


def test_permanent_file_failure_is_recorded_as_partial(tmp_path, monkeypatch):
    _setup_db(tmp_path, monkeypatch)

    async def fake_push(campaign_id, chat_id="", send_file=True, app_id="",
                        send_card=True):
        return {
            "ok": False,
            "card_sent": True,
            "file_sent": False,
            "error": "缺少文件权限",
            "retryable": False,
            "provider_code": "99999999",
        }

    monkeypatch.setattr(
        feishu_delivery, "push_price_report_to_feishu", fake_push,
    )
    row = feishu_delivery.enqueue_report(43, chat_id="oc_group")
    done = asyncio.run(feishu_delivery.deliver_now(row["id"]))
    assert done["status"] == "partial"
    assert done["result"]["provider_code"] == "99999999"
    assert done["result"]["retry_scheduled"] is False
