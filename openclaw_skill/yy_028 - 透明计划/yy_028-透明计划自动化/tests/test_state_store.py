"""StateStore 单元测试：UPC 绑定幂等 / 同步记录 / 断点 / 错误汇总"""

import os
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from core.state_store import StateStore


class TestStateStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = StateStore(os.path.join(self.tmp.name, "test_state.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_upc_binding_idempotent(self):
        self.assertIsNone(self.store.get_upc_binding("B0G5PQ2B48"))
        self.store.save_upc_binding("B0G5PQ2B48", "730198744584", "Seagoodbye")
        binding = self.store.get_upc_binding("B0G5PQ2B48")
        self.assertEqual(binding["upc"], "730198744584")
        self.assertTrue(self.store.is_upc_used("730198744584"))

        # 重复配对同一 ASIN：覆盖更新，不产生重复行
        self.store.save_upc_binding("B0G5PQ2B48", "730198744585", "Seagoodbye")
        self.assertEqual(self.store.get_upc_binding("B0G5PQ2B48")["upc"], "730198744585")
        self.assertTrue(self.store.is_upc_used("730198744585"))
        self.assertFalse(self.store.is_upc_used("730198744584"))  # 旧 UPC 不再占用

    def test_sync_record_and_idempotency(self):
        self.assertFalse(self.store.is_synced("jilmart", "B0G5PQ2B48"))
        self.store.save_sync_record("jilmart", "B0G5PQ2B48", "成功")
        self.assertTrue(self.store.is_synced("jilmart", "B0G5PQ2B48"))

        self.store.save_sync_record("jilmart", "B0G5PQ2B48", "失败", sync_date="2026-08-01")
        self.store.save_sync_record("jilmart", "B0G5PQ2B48", "成功", sync_date="2026-08-02")
        # 同店同 ASIN 有失败记录：不被当作已同步
        self.assertFalse(self.store.is_synced("jilmart", "B0G5PQ2B48", "2026-08-01"))
        self.assertTrue(self.store.is_synced("jilmart", "B0G5PQ2B48", "2026-08-02"))

    def test_checkpoint(self):
        self.assertIsNone(self.store.get_checkpoint("sync", "jilmart"))
        self.store.set_checkpoint("sync", "jilmart", "done", "2026-08-01")
        cp = self.store.get_checkpoint("sync", "jilmart")
        self.assertEqual(cp["step"], "done")
        self.assertEqual(cp["payload"], "2026-08-01")
        self.store.clear_checkpoint("sync", "jilmart")
        self.assertIsNone(self.store.get_checkpoint("sync", "jilmart"))

    def test_errors(self):
        self.store.add_error("jilmart", "B000", "download", "下载失败", error_date="2026-08-01")
        self.store.add_error("Seagoodbye", "", "import", "导入失败", error_date="2026-08-02")
        rows = self.store.list_errors("2026-08-01")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["store"], "jilmart")
        rows_all = self.store.list_errors()
        self.assertEqual(len(rows_all), 2)
        self.assertEqual(rows_all[0]["store"], "jilmart")
        self.store.clear_errors()
        self.assertEqual(len(self.store.list_errors()), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
