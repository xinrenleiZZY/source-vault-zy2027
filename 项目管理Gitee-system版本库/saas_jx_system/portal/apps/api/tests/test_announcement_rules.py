from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from app.services.feishu_targets import select_feishu_target
from app.schemas.notification import (
    AnnouncementDraftRequest,
    AnnouncementSendRequest,
)


class AnnouncementRuleTests(unittest.TestCase):
    def test_send_uses_explicit_iam_user_uids(self) -> None:
        req = AnnouncementSendRequest(
            title="测试",
            audience_type="users",
            user_uids=[3, 9],
            sync_feishu=True,
        )
        self.assertEqual(req.selected_user_ids, [3, 9])
        self.assertTrue(req.sync_feishu)

    def test_ambiguous_legacy_user_ids_field_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            AnnouncementSendRequest(
                title="错误请求",
                audience_type="users",
                user_ids=[1],
            )

    def test_third_party_send_can_use_user_names_without_uids(self) -> None:
        req = AnnouncementSendRequest(
            title="第三方通知",
            audience_type="users",
            user_names=["Zenyth · 钟元"],
            sync_feishu=True,
        )
        self.assertEqual(req.user_names, ["Zenyth · 钟元"])
        self.assertEqual(req.selected_user_ids, [])

    def test_user_names_and_user_uids_are_mutually_exclusive(self) -> None:
        with self.assertRaises(ValidationError):
            AnnouncementSendRequest(
                title="错误请求",
                audience_type="users",
                user_uids=[9],
                user_names=["Zenyth · 钟元"],
            )

    def test_hr_employee_name_supports_scalar_and_list(self) -> None:
        scalar = AnnouncementSendRequest(
            title="人事通知",
            audience_type="users",
            employee_name="钟正洋",
        )
        multiple = AnnouncementSendRequest(
            title="人事通知",
            audience_type="users",
            employee_name=["钟正洋", "张三"],
        )
        self.assertEqual(scalar.employee_names, ["钟正洋"])
        self.assertEqual(multiple.employee_names, ["钟正洋", "张三"])

    def test_employee_name_and_names_are_mutually_exclusive(self) -> None:
        with self.assertRaises(ValidationError):
            AnnouncementSendRequest(
                title="错误请求",
                audience_type="users",
                employee_name="钟正洋",
                user_names=["Zenyth · 钟元"],
            )

    def test_draft_can_be_saved_before_selecting_recipients(self) -> None:
        req = AnnouncementDraftRequest(
            title="未完成草稿",
            audience_type="users",
            user_uids=[],
        )
        self.assertEqual(req.selected_user_ids, [])

    def test_notification_binding_has_priority_over_employee_binding(self) -> None:
        target = select_feishu_target(
            "ou_notification",
            (
                "C_HUANRONG",
                {
                    "open_id": "ou_attendance",
                    "open_id_app_id": "cli_aa7831f43a381cf5",
                },
            ),
        )
        self.assertIsNotNone(target)
        self.assertEqual(target.source, "notification_binding")
        self.assertEqual(target.open_id, "ou_notification")

    def test_employee_attendance_bot_is_used_when_notification_unbound(self) -> None:
        with patch.dict(
            os.environ,
            {"FEISHU_HR_REMINDER_APP_SECRET": "test-secret"},
            clear=False,
        ):
            target = select_feishu_target(
                None,
                (
                    "C_HUANRONG",
                    {
                        "open_id": "ou_attendance",
                        "open_id_app_id": "cli_aa7831f43a381cf5",
                    },
                ),
            )
        self.assertIsNotNone(target)
        self.assertEqual(target.source, "employee_binding")
        self.assertEqual(target.app_id, "cli_aa7831f43a381cf5")
        self.assertEqual(target.app_secret, "test-secret")
        self.assertIsNone(target.configuration_error)

    def test_company_mapping_resolves_attendance_app_when_detail_lacks_app_id(self) -> None:
        with patch.dict(
            os.environ,
            {"FEISHU_JIUSHENG_ATTENDANCE_APP_SECRET": "test-secret"},
            clear=False,
        ):
            target = select_feishu_target(
                None,
                ("C_JIUSHENG", {"open_id": "ou_jiu"}),
            )
        self.assertIsNotNone(target)
        self.assertEqual(target.app_id, "cli_aa7107f0e5385d3f")
        self.assertIsNone(target.configuration_error)

    def test_employee_target_without_secret_is_failure_not_unbound(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            target = select_feishu_target(
                None,
                (
                    "C_HUANRONG",
                    {
                        "open_id": "ou_attendance",
                        "open_id_app_id": "cli_aa7831f43a381cf5",
                    },
                ),
            )
        self.assertIsNotNone(target)
        self.assertEqual(target.source, "employee_binding")
        self.assertIn("FEISHU_HR_REMINDER_APP_SECRET", target.configuration_error)


if __name__ == "__main__":
    unittest.main()
