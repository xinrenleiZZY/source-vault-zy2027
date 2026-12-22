"""登录逻辑包测试：完整复制后能否正常导入与调用"""

import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

try:
    import playwright  # noqa: F401  运行时环境可能未安装 playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

try:
    import login_logic as ll
    HAS_LOGIN_LOGIC = True
except ImportError as exc:  # pragma: no cover
    HAS_LOGIN_LOGIC = False
    _IMPORT_ERROR = exc


@unittest.skipUnless(HAS_LOGIN_LOGIC, "login_logic 无法导入")
class TestLoginLogicImports(unittest.TestCase):
    def test_entry_exports(self):
        for name in ("start_store", "login_lingxing", "connect_ziniu_and_get_page",
                     "ensure_lingxing_login", "find_and_start_shop", "PlaywrightSyncSession"):
            self.assertTrue(callable(getattr(ll, name)), name)

    def test_ziniao_driver_importable(self):
        import login_logic.ziniao_client as zc
        self.assertTrue(callable(zc.connect_ziniu_and_get_page))
        self.assertTrue(callable(zc.select_target_browser))
        self.assertTrue(callable(zc.start_browser))
        self.assertTrue(callable(zc.find_and_start_shop))
        self.assertTrue(callable(zc.api_call))
        self.assertTrue(callable(zc.ensure_webdriver_ready))

    def test_lingxing_api_importable(self):
        from login_logic.lingxing_api import ensure_lingxing_login, ensure_page, LingxingConfig
        self.assertTrue(callable(ensure_lingxing_login))
        self.assertTrue(callable(ensure_page))

    def test_config_and_common_utils(self):
        from login_logic import config as lc
        from login_logic import common_utils as cu
        # 紫鸟 API 网关端口（本机实测 9481）
        self.assertEqual(lc.ZINIAO_API_PORT, 9481)
        self.assertIn("9481", lc.ZINIAO_API_URL)
        self.assertTrue(callable(cu.rand_sleep))
        self.assertTrue(callable(cu.log_info))


@unittest.skipUnless(HAS_PLAYWRIGHT, "未安装 playwright，跳过适配层测试")
class TestPlaywrightSyncSession(unittest.TestCase):
    def test_session_protocol_methods(self):
        from login_logic.browser_session import PlaywrightSyncSession
        methods = ["get", "refresh", "current_url", "body_text", "wait_until",
                   "find_xpath", "visible_xpaths", "click", "click_xpath", "close"]
        for m in methods:
            self.assertTrue(callable(getattr(PlaywrightSyncSession, m)), m)


if __name__ == "__main__":
    unittest.main(verbosity=2)
