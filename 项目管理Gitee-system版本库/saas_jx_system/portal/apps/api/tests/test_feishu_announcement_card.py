from __future__ import annotations

import unittest

from app.services.feishu import build_announcement_card


def _elements(card: dict, tag: str) -> list[dict]:
    return [item for item in card.get("elements", []) if item.get("tag") == tag]


class FeishuAnnouncementCardTests(unittest.TestCase):
    def test_info_card_contains_title_body_and_button(self) -> None:
        card = build_announcement_card(
            title="门户维护通知",
            content="今晚 22:00 进行维护。",
            announcement_type="info",
            href="http://192.168.0.193:7700/maintenance",
            published_at="2026-12-25 10:30",
        )
        self.assertEqual(card["header"]["template"], "blue")
        self.assertEqual(
            card["header"]["title"]["content"],
            "门户维护通知",
        )
        self.assertEqual(
            _elements(card, "div")[0]["text"]["content"],
            "今晚 22:00 进行维护。",
        )
        actions = _elements(card, "action")
        self.assertEqual(
            actions[0]["actions"][0]["url"],
            "http://192.168.0.193:7700/maintenance",
        )
        note = _elements(card, "note")[0]["elements"][0]["content"]
        self.assertIn("信息公告", note)
        self.assertIn("2026-12-25 10:30", note)

    def test_error_card_uses_red_template_and_graceful_empty_body(self) -> None:
        card = build_announcement_card(
            title="紧急通知",
            content=None,
            announcement_type="error",
        )
        self.assertEqual(card["header"]["template"], "red")
        self.assertEqual(
            _elements(card, "div")[0]["text"]["content"],
            "请查看门户公告详情。",
        )
        self.assertFalse(_elements(card, "action"))

    def test_success_and_warning_use_distinct_card_colors(self) -> None:
        success = build_announcement_card(
            title="完成",
            content="操作完成",
            announcement_type="success",
        )
        warning = build_announcement_card(
            title="提醒",
            content="请及时处理",
            announcement_type="warning",
        )
        self.assertEqual(success["header"]["template"], "green")
        self.assertEqual(warning["header"]["template"], "orange")


if __name__ == "__main__":
    unittest.main()
