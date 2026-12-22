from datetime import datetime
from pathlib import Path
from unittest import TestCase
from zoneinfo import ZoneInfo

from app.config import RuntimeConfig
from app.events import classify_reply, parse_message_text


def make_config() -> RuntimeConfig:
    return RuntimeConfig(
        settings_file=Path("settings.json"),
        bot_app_id="cli_test",
        target_chat_ids=frozenset({"oc_test"}),
        data_dir=Path("data"),
        heartbeat_file=Path("data/heartbeat.json"),
        timezone_name="Asia/Shanghai",
        start_hour=8,
        end_hour=10,
        weekdays=frozenset({1, 2, 3, 4, 5}),
        poll_seconds=10,
        restart_seconds=60,
        product_service_url="http://product-service:8000",
        product_service_token="",
        identity_api_url="http://identity-api:8088",
        identity_api_token="test-token",
        always_connected=False,
        max_runtime_seconds=0,
    )


class RuntimeTests(TestCase):
    def test_active_only_on_weekday_window(self) -> None:
        config = make_config()
        zone = ZoneInfo("Asia/Shanghai")
        self.assertTrue(config.is_active(datetime(2026, 11, 6, 8, 0, tzinfo=zone)))
        self.assertTrue(config.is_active(datetime(2026, 11, 6, 9, 59, tzinfo=zone)))
        self.assertFalse(config.is_active(datetime(2026, 11, 6, 10, 0, tzinfo=zone)))
        self.assertFalse(config.is_active(datetime(2026, 11, 7, 9, 0, tzinfo=zone)))

    def test_reply_classification(self) -> None:
        self.assertEqual(classify_reply("不需要修改。"), "no_change")
        self.assertEqual(classify_reply(" 已修改 "), "updated")
        self.assertEqual(classify_reply("@_user_1 已修改"), "updated")
        self.assertIsNone(classify_reply("已经处理"))
        self.assertEqual(parse_message_text('{"text":"已修改"}'), "已修改")
