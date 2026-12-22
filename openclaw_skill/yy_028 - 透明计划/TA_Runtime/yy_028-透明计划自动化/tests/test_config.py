"""配置层冒烟测试：默认值 / 环境变量端口 / config.example 合法性"""

import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import config.settings as settings
from config.store_mapping import STORE_MAPPING, SYNC_STORES


class TestConfig(unittest.TestCase):
    def test_defaults(self):
        # 紫鸟共用固定端口 9222；谷歌浏览器（领星）固定 16600
        self.assertEqual(settings.ZINIAO["cdp_port"], 9222)
        self.assertEqual(settings.LX_BROWSER["cdp_port"], 16600)
        self.assertEqual(len(STORE_MAPPING), 16)
        self.assertEqual(len(SYNC_STORES), 8)
        self.assertEqual(settings.resolve_cdp_port("", 9222), 9222)
        self.assertEqual(settings.resolve_cdp_port("Seagoodbye", 9222), 9222)

    def test_env_port_override(self):
        old = os.environ.get("ZINIAO_CDP_PORT")
        os.environ["ZINIAO_CDP_PORT"] = "9222"
        try:
            # reload 后应读取环境变量
            import importlib
            reloaded = importlib.reload(settings)
            self.assertEqual(reloaded.resolve_cdp_port(""), 9222)
        finally:
            if old is None:
                os.environ.pop("ZINIAO_CDP_PORT", None)
            else:
                os.environ["ZINIAO_CDP_PORT"] = old

    def test_config_example_is_valid_json(self):
        example = os.path.join(PROJECT_ROOT, "config.json.example")
        with open(example, encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertIn("lingxing", cfg)
        self.assertIn("ziniao", cfg)
        self.assertIn("stores", cfg["ziniao"])
        self.assertEqual(len(cfg["sync_stores"]), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
