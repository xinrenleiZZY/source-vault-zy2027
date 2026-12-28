from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import (
    DesignCheckBatch,
    DesignCheckRecipient,
    DesignCheckRecipientDelivery,
)
from app.services import design_checks


class DesignCheckPrivateFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        self.original_session = design_checks.SessionLocal
        self.original_init = design_checks.init_db
        self.original_bot = design_checks.get_bot_by_app_id
        self.original_send_card = design_checks.send_card
        self.original_send_markdown = design_checks.send_markdown_stream
        self.original_update_markdown = design_checks.update_markdown_message
        design_checks.SessionLocal = self.session_factory
        design_checks.init_db = lambda: Base.metadata.create_all(self.engine)
        design_checks.get_bot_by_app_id = lambda *_args, **_kwargs: {
            "app_id": "cli_test",
            "app_secret": "secret_test",
        }
        self.today = design_checks._now().date()

    def tearDown(self) -> None:
        design_checks.SessionLocal = self.original_session
        design_checks.init_db = self.original_init
        design_checks.get_bot_by_app_id = self.original_bot
        design_checks.send_card = self.original_send_card
        design_checks.send_markdown_stream = self.original_send_markdown
        design_checks.update_markdown_message = self.original_update_markdown
        self.engine.dispose()

    def _create_batch(self, recipient_names: list[tuple[str, str]]) -> tuple[int, list[int]]:
        db = self.session_factory()
        try:
            batch = DesignCheckBatch(
                check_date=self.today.isoformat(),
                chat_id="oc_design_test",
                chat_name="设计确认测试群",
                bot_app_id="cli_test",
                deadline_at=design_checks._now() + timedelta(hours=2),
                is_test=False,
            )
            db.add(batch)
            db.flush()
            recipients = []
            for name, open_id in recipient_names:
                item = DesignCheckRecipient(
                    batch_id=batch.id,
                    name=name,
                    open_id=open_id,
                )
                db.add(item)
                db.flush()
                recipients.append(item.id)
            db.commit()
            return batch.id, recipients
        finally:
            db.close()

    @staticmethod
    def _element_text(elements: list[dict]) -> str:
        return "\n".join(
            str((item.get("text") or {}).get("content") or "")
            for item in elements
        )

    def test_private_cards_and_only_failed_recipient_falls_back_to_group(self) -> None:
        batch_id, _ = self._create_batch(
            [("乔天智", "ou_qiao"), ("翁淇特", "ou_weng")]
        )
        calls = []

        def fake_send_card(**kwargs):
            calls.append(kwargs)
            if kwargs["chat_id"] == "ou_qiao":
                return True, "om_private_qiao"
            if kwargs["chat_id"] == "ou_weng":
                return False, "私聊不可用"
            return True, "om_group_weng"

        design_checks.send_card = fake_send_card
        ensure = lambda **_kwargs: {
            "batch_id": batch_id,
            "created": False,
            "message_id": "",
        }
        today_value = self.today

        with (
            patch.object(design_checks, "ensure_design_batch", ensure),
            patch.object(
                design_checks,
                "date",
                type(
                    "FixedDate",
                    (date,),
                    {"today": classmethod(lambda cls: today_value)},
                ),
            ),
        ):
            result = design_checks.send_design_check()

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["delivered_count"], 2)
        self.assertEqual(
            [call["chat_id"] for call in calls],
            ["ou_qiao", "ou_weng", "oc_design_test"],
        )
        self.assertIn("翁淇特", self._element_text(calls[2]["elements"]))
        self.assertNotIn("乔天智", self._element_text(calls[2]["elements"]))

        db = self.session_factory()
        try:
            batch = db.get(DesignCheckBatch, batch_id)
            deliveries = (
                db.query(DesignCheckRecipientDelivery)
                .filter(DesignCheckRecipientDelivery.batch_id == batch_id)
                .order_by(DesignCheckRecipientDelivery.id)
                .all()
            )
            self.assertEqual(batch.message_id, "om_private_qiao")
            self.assertEqual(
                [(item.channel, item.status) for item in deliveries],
                [
                    ("private", "sent"),
                    ("private", "failed"),
                    ("group_fallback", "sent"),
                ],
            )
        finally:
            db.close()

    def test_direct_private_text_reply_and_receipt_update(self) -> None:
        batch_id, recipient_ids = self._create_batch([("翁淇特", "ou_weng")])
        recipient_id = recipient_ids[0]
        db = self.session_factory()
        try:
            batch = db.get(DesignCheckBatch, batch_id)
            delivery = DesignCheckRecipientDelivery(
                batch_id=batch_id,
                recipient_id=recipient_id,
                channel=design_checks.CARD_CHANNEL_PRIVATE,
                target="ou_weng",
                status="sent",
                message_id="om_private_card",
                sent_at=datetime.now(),
            )
            db.add(delivery)
            batch.message_id = "om_private_card"
            db.commit()
        finally:
            db.close()
        today_value = self.today

        with patch.object(
            design_checks,
            "date",
            type(
                "FixedDate",
                (date,),
                {"today": classmethod(lambda cls: today_value)},
            ),
        ):
            first = design_checks.record_design_response(
                open_id="ou_weng",
                answer="no_change",
                source="message",
                response_message_id="om_user_message_1",
                raw_text="不需要修改",
            )

        self.assertEqual(first["status"], "accepted")
        receipt_calls = []

        def fake_send_markdown(target, md_text, **_kwargs):
            receipt_calls.append((target, md_text))
            return True, "om_receipt"

        design_checks.send_markdown_stream = fake_send_markdown
        first_receipt = design_checks.deliver_design_receipt(
            batch_id=batch_id,
            recipient_id=recipient_id,
        )
        self.assertEqual(first_receipt["status"], "success")
        self.assertEqual(receipt_calls[0][0], "ou_weng")
        self.assertIn("记录结果：不需要修改", receipt_calls[0][1])

        with patch.object(
            design_checks,
            "date",
            type(
                "FixedDate",
                (date,),
                {"today": classmethod(lambda cls: today_value)},
            ),
        ):
            second = design_checks.record_design_response(
                open_id="ou_weng",
                answer="updated",
                source="message",
                response_message_id="om_user_message_2",
                raw_text="已修改",
            )
        self.assertEqual(second["status"], "accepted")
        update_calls = []

        def fake_update_markdown(message_id, md_text, **_kwargs):
            update_calls.append((message_id, md_text))
            return True, "更新成功"

        design_checks.update_markdown_message = fake_update_markdown
        second_receipt = design_checks.deliver_design_receipt(
            batch_id=batch_id,
            recipient_id=recipient_id,
        )
        self.assertEqual(second_receipt["status"], "updated")
        self.assertEqual(update_calls[0][0], "om_receipt")
        self.assertIn("记录结果：已修改", update_calls[0][1])

        db = self.session_factory()
        try:
            delivery = db.query(DesignCheckRecipientDelivery).one()
            self.assertEqual(delivery.receipt_message_id, "om_receipt")
            self.assertIn("记录结果：已修改", delivery.receipt_text)
        finally:
            db.close()

    def test_reconcile_scans_only_private_chat_and_replays_in_order(self) -> None:
        batch_id, recipient_ids = self._create_batch([("翁淇特", "ou_weng")])
        recipient_id = recipient_ids[0]
        base = design_checks._now().replace(tzinfo=design_checks.LOCAL_TZ)
        db = self.session_factory()
        try:
            db.add(
                DesignCheckRecipientDelivery(
                    batch_id=batch_id,
                    recipient_id=recipient_id,
                    channel=design_checks.CARD_CHANNEL_PRIVATE,
                    target="ou_weng",
                    status="sent",
                    message_id="om_private_card",
                    sent_at=design_checks._now(),
                )
            )
            db.commit()
        finally:
            db.close()

        message_time_1 = int((base - timedelta(minutes=2)).timestamp() * 1000)
        message_time_2 = int((base - timedelta(minutes=1)).timestamp() * 1000)
        messages = [
            {
                "message_id": "om_missed_1",
                "msg_type": "text",
                "create_time": str(message_time_1),
                "sender": {"id": "ou_weng"},
                "body": {"content": '{"text":"不需要修改"}'},
            },
            {
                "message_id": "om_missed_2",
                "msg_type": "text",
                "create_time": str(message_time_2),
                "sender": {"id": "ou_weng"},
                "body": {"content": '{"text":"已修改"}'},
            },
            {
                "message_id": "om_other",
                "msg_type": "text",
                "create_time": str(message_time_2),
                "sender": {"id": "ou_other"},
                "body": {"content": '{"text":"不需要修改"}'},
            },
        ]
        receipt_sends = []
        receipt_updates = []
        design_checks.send_markdown_stream = lambda target, md, **_kwargs: (
            receipt_sends.append((target, md)) or (True, "om_receipt")
        )
        design_checks.update_markdown_message = lambda message_id, md, **_kwargs: (
            receipt_updates.append((message_id, md)) or (True, "更新成功")
        )
        today_value = self.today
        fixed_date = type(
            "FixedDate",
            (date,),
            {"today": classmethod(lambda cls: today_value)},
        )

        with (
            patch.object(design_checks, "date", fixed_date),
            patch.object(
                design_checks,
                "get_tenant_access_token",
                return_value=(True, "test-token"),
            ),
            patch.object(design_checks, "_private_chat_id", return_value="oc_p2p_weng"),
            patch.object(design_checks, "_chat_messages", return_value=messages),
        ):
            first = design_checks.reconcile_design_check_messages(batch_id=batch_id)
            second = design_checks.reconcile_design_check_messages(batch_id=batch_id)

        self.assertEqual(first["results"][0]["accepted"], 2)
        self.assertEqual(second["results"][0]["duplicates"], 2)
        self.assertEqual(len(receipt_sends), 1)
        self.assertEqual(len(receipt_updates), 1)

        db = self.session_factory()
        try:
            recipient = db.get(DesignCheckRecipient, recipient_id)
            self.assertEqual(recipient.answer, "updated")
            self.assertEqual(recipient.answer_label, "已修改")
        finally:
            db.close()

    def test_reconcile_recovers_quoted_group_fallback_message(self) -> None:
        batch_id, recipient_ids = self._create_batch([("乔天智", "ou_qiao")])
        recipient_id = recipient_ids[0]
        base = design_checks._now().replace(tzinfo=design_checks.LOCAL_TZ)
        db = self.session_factory()
        try:
            db.add_all(
                [
                    DesignCheckRecipientDelivery(
                        batch_id=batch_id,
                        recipient_id=recipient_id,
                        channel=design_checks.CARD_CHANNEL_PRIVATE,
                        target="ou_qiao",
                        status="failed",
                        error="230013",
                    ),
                    DesignCheckRecipientDelivery(
                        batch_id=batch_id,
                        recipient_id=recipient_id,
                        channel=design_checks.CARD_CHANNEL_GROUP_FALLBACK,
                        target="oc_design_test",
                        status="sent",
                        message_id="om_group_fallback",
                        sent_at=design_checks._now(),
                    ),
                ]
            )
            db.commit()
        finally:
            db.close()

        message_time = int((base - timedelta(minutes=3)).timestamp() * 1000)
        messages = [
            {
                "message_id": "om_qiao_group_reply",
                "msg_type": "text",
                "create_time": str(message_time),
                "sender": {"id": "ou_qiao"},
                "parent_id": "om_group_fallback",
                "root_id": "om_group_fallback",
                "body": {"content": '{"text":"@_user_1 已修改"}'},
            },
            {
                "message_id": "om_unrelated",
                "msg_type": "text",
                "create_time": str(message_time),
                "sender": {"id": "ou_qiao"},
                "parent_id": "om_other_card",
                "root_id": "om_other_card",
                "body": {"content": '{"text":"不需要修改"}'},
            },
        ]
        receipt_calls = []
        design_checks.send_markdown_stream = lambda target, md, **_kwargs: (
            receipt_calls.append((target, md)) or (True, "om_group_receipt")
        )
        today_value = self.today
        fixed_date = type(
            "FixedDate",
            (date,),
            {"today": classmethod(lambda cls: today_value)},
        )

        with (
            patch.object(design_checks, "date", fixed_date),
            patch.object(
                design_checks,
                "get_tenant_access_token",
                return_value=(True, "test-token"),
            ),
            patch.object(design_checks, "_chat_messages", return_value=messages),
        ):
            first = design_checks.reconcile_design_check_messages(batch_id=batch_id)
            second = design_checks.reconcile_design_check_messages(batch_id=batch_id)

        self.assertEqual(first["results"][0]["group_accepted"], 1)
        self.assertEqual(second["results"][0]["group_duplicates"], 1)
        self.assertEqual(receipt_calls[0][0], "oc_design_test")
        self.assertIn("记录结果：已修改", receipt_calls[0][1])

        db = self.session_factory()
        try:
            recipient = db.get(DesignCheckRecipient, recipient_id)
            self.assertEqual(recipient.answer, "updated")
            delivery = (
                db.query(DesignCheckRecipientDelivery)
                .filter(
                    DesignCheckRecipientDelivery.recipient_id == recipient_id,
                    DesignCheckRecipientDelivery.channel
                    == design_checks.CARD_CHANNEL_GROUP_FALLBACK,
                )
                .one()
            )
            self.assertEqual(delivery.receipt_message_id, "om_group_receipt")
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
