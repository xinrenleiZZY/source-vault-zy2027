from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.services.feishu import oauth_tenant_allowed


class FeishuOAuthScopeTests(unittest.TestCase):
    def test_only_explicit_tenant_can_use_hub_oauth_app(self) -> None:
        with patch.dict(
            os.environ,
            {"FEISHU_OAUTH_ALLOWED_TENANT_CODES": "hzxjt"},
            clear=False,
        ):
            self.assertTrue(oauth_tenant_allowed("hzxjt"))
            self.assertFalse(oauth_tenant_allowed("jxspace-huanrong"))
            self.assertFalse(oauth_tenant_allowed("jxspace-jiusheng"))

    def test_company_bot_tenant_is_not_mistaken_for_the_hub(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(oauth_tenant_allowed("hzxjt"))
            self.assertFalse(oauth_tenant_allowed("jxspace-huanrong"))


if __name__ == "__main__":
    unittest.main()
