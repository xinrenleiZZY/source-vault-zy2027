"""采购进度任务中心调度器测试。"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

_DB_FILE = Path(tempfile.gettempdir()) / "jxspace_purchase_scheduler_test.db"
if _DB_FILE.exists():
    _DB_FILE.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_FILE.as_posix()}"
os.environ["PURCHASE_BACKEND"] = "legacy"

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import PurchaseLog, PurchaseSetting  # noqa: E402
from app.runner import run_legacy  # noqa: E402
from app.scheduler import PurchaseScheduler  # noqa: E402


class PurchaseSchedulerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        db = SessionLocal()
        try:
            db.query(PurchaseLog).delete()
            db.query(PurchaseSetting).delete()
            db.commit()
        finally:
            db.close()
        self.scheduler = PurchaseScheduler()
        self.scheduler.start()

    def tearDown(self) -> None:
        self.scheduler.shutdown()

    def test_status_exposes_four_business_tasks(self) -> None:
        status = self.scheduler.status()
        self.assertEqual(status["total_tasks"], 4)
        self.assertEqual(
            {task["slot"] for task in status["tasks"]},
            {"morning", "due", "evening", "nightly"},
        )
        self.assertEqual(status["enabled_count"], 0)

    def test_due_dry_run_uses_single_due_argument(self) -> None:
        result = run_legacy("due", dry_run=True)
        self.assertEqual(result["status"], "success")
        self.assertIn("参数 --due", result["detail"])
        self.assertNotIn("--due-type", result["detail"])

    def test_nightly_dry_run_uses_nightly_argument(self) -> None:
        result = run_legacy("nightly", dry_run=True)
        self.assertEqual(result["status"], "success")
        self.assertIn("参数 --nightly", result["detail"])

    def test_task_can_start_and_stop_independently(self) -> None:
        moved = self.scheduler.set_task_enabled("due", True)
        due = next(task for task in moved["tasks"] if task["slot"] == "due")
        self.assertTrue(due["enabled"])
        self.assertIsNotNone(due["next_run"])
        self.assertEqual(moved["enabled_count"], 1)

        stopped = self.scheduler.set_task_enabled("due", False)
        due = next(task for task in stopped["tasks"] if task["slot"] == "due")
        self.assertFalse(due["enabled"])
        self.assertIsNone(due["next_run"])
        self.assertEqual(stopped["enabled_count"], 0)

    def test_global_restart_preserves_individual_choices(self) -> None:
        self.scheduler.set_enabled(True)
        self.assertEqual(self.scheduler.status()["enabled_count"], 4)

        self.scheduler.set_task_enabled("evening", False)
        self.scheduler.set_enabled(False)
        self.assertEqual(self.scheduler.status()["enabled_count"], 0)

        self.scheduler.set_enabled(True)
        restored = self.scheduler.status()
        self.assertEqual(restored["enabled_count"], 3)
        evening = next(task for task in restored["tasks"] if task["slot"] == "evening")
        self.assertFalse(evening["enabled"])

    def test_status_includes_latest_task_run(self) -> None:
        db = SessionLocal()
        try:
            db.add(
                PurchaseLog(
                    slot="due",
                    status="success",
                    sent_count=2,
                    detail="合并到期提醒完成",
                )
            )
            db.commit()
        finally:
            db.close()

        due = next(
            task for task in self.scheduler.status()["tasks"]
            if task["slot"] == "due"
        )
        self.assertEqual(due["last_status"], "success")
        self.assertEqual(due["last_sent_count"], 2)
        self.assertEqual(due["last_detail"], "合并到期提醒完成")

    def test_status_uses_only_latest_log_for_each_slot(self) -> None:
        db = SessionLocal()
        try:
            db.add_all(
                [
                    PurchaseLog(slot="morning", status="success", detail="旧记录"),
                    PurchaseLog(slot="morning", status="failed", detail="新记录"),
                    PurchaseLog(slot="due", status="success", detail="到期完成"),
                ]
            )
            db.commit()
        finally:
            db.close()

        tasks = {
            item["slot"]: item
            for item in self.scheduler.status()["tasks"]
        }
        self.assertEqual(tasks["morning"]["last_status"], "failed")
        self.assertEqual(tasks["morning"]["last_detail"], "新记录")
        self.assertEqual(tasks["due"]["last_detail"], "到期完成")


if __name__ == "__main__":
    unittest.main()
