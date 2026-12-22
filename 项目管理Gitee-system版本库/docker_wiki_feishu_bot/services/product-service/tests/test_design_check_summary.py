from __future__ import annotations

import unittest
from datetime import datetime

from app.db import Base
from app.models import (
    DesignCheckBatch,
    DesignCheckRecipient,
    DesignCheckSummaryDelivery,
)
from app.services import design_checks
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class DesignCheckSummaryDeliveryTests(unittest.TestCase):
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
        self.original_send = design_checks.send_card
        design_checks.SessionLocal = self.session_factory
        design_checks.init_db = lambda: Base.metadata.create_all(self.engine)
        design_checks.get_bot_by_app_id = lambda *_args, **_kwargs: {
            "app_id": "cli_test",
            "app_secret": "secret_test",
        }
        self.calls = []
        self.send_results = []

        def fake_send_card(**kwargs):
            self.calls.append(kwargs)
            if self.send_results:
                return self.send_results.pop(0)
            return True, f"om_{len(self.calls)}"

        design_checks.send_card = fake_send_card
        self.batch_id = self._create_batch()

    def tearDown(self) -> None:
        design_checks.SessionLocal = self.original_session
        design_checks.init_db = self.original_init
        design_checks.get_bot_by_app_id = self.original_bot
        design_checks.send_card = self.original_send
        self.engine.dispose()

    def _create_batch(self) -> int:
        db = self.session_factory()
        try:
            batch = DesignCheckBatch(
                check_date="2026-12-03",
                chat_id="oc_design_test",
                chat_name="设计确认测试群",
                bot_app_id="cli_test",
                message_id="om_card",
                deadline_at=datetime(2026, 12, 3, 9, 30),
                is_test=False,
            )
            db.add(batch)
            db.flush()
            db.add_all(
                [
                    DesignCheckRecipient(
                        batch_id=batch.id,
                        name="乔天智",
                        open_id="ou_qiao",
                        answer="no_change",
                        answer_label="不需要修改",
                        responded_at=datetime(2026, 12, 3, 9, 5),
                        is_late=False,
                    ),
                    DesignCheckRecipient(
                        batch_id=batch.id,
                        name="翁淇特",
                        open_id="ou_weng",
                        answer="updated",
                        answer_label="已修改",
                        responded_at=datetime(2026, 12, 3, 9, 32),
                        is_late=True,
                    ),
                    DesignCheckRecipient(
                        batch_id=batch.id,
                        name="郑康敏",
                        open_id="ou_zheng",
                    ),
                ]
            )
            db.commit()
            return batch.id
        finally:
            db.close()

    @staticmethod
    def _card_text(call: dict) -> str:
        contents = []
        for element in call["elements"]:
            text = element.get("text") or {}
            if text.get("content"):
                contents.append(str(text["content"]))
        return "\n".join(contents)

    def test_sends_group_and_supervisor_with_each_choice(self) -> None:
        result = design_checks.finalize_design_check(batch_id=self.batch_id)

        self.assertEqual(result["status"], "success")
        self.assertEqual([call["chat_id"] for call in self.calls], [
            "oc_design_test",
            "ou_1c950f7c90ec19e8f8758c00cf76ff51",
        ])
        private_text = self._card_text(self.calls[1])
        self.assertIn("乔天智：不需要修改（按时 09:05）", private_text)
        self.assertIn("翁淇特：已修改（逾期 09:32）", private_text)
        self.assertIn("郑康敏：未回复", private_text)
        self.assertNotIn("乔天智：不需要修改（按时 09:05）", self._card_text(self.calls[0]))

        repeat = design_checks.finalize_design_check(batch_id=self.batch_id)
        self.assertEqual(repeat["status"], "duplicate")
        self.assertEqual(len(self.calls), 2)

    def test_retry_only_sends_the_failed_private_channel(self) -> None:
        self.send_results = [(True, "om_group"), (False, "私聊发送失败")]
        first = design_checks.finalize_design_check(batch_id=self.batch_id)
        self.assertEqual(first["status"], "partial")

        second = design_checks.finalize_design_check(batch_id=self.batch_id)
        self.assertEqual(second["status"], "success")
        self.assertEqual(
            [call["chat_id"] for call in self.calls],
            [
                "oc_design_test",
                "ou_1c950f7c90ec19e8f8758c00cf76ff51",
                "ou_1c950f7c90ec19e8f8758c00cf76ff51",
            ],
        )

        db = self.session_factory()
        try:
            deliveries = (
                db.query(DesignCheckSummaryDelivery)
                .filter(DesignCheckSummaryDelivery.batch_id == self.batch_id)
                .order_by(DesignCheckSummaryDelivery.channel)
                .all()
            )
            self.assertEqual(
                [(item.channel, item.status) for item in deliveries],
                [
                    ("group", "sent"),
                    ("supervisor_private", "sent"),
                ],
            )
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
