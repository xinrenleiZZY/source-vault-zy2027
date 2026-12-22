import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import git_proxy


class GitProxyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [
            patch.object(git_proxy, "DATA_ROOT", root),
            patch.object(
                git_proxy,
                "PROXY_CONFIG_PATH",
                root / "git_proxy.json",
            ),
            patch.object(
                git_proxy,
                "PROXY_KEY_PATH",
                root / ".secrets" / "git_proxy.key",
            ),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self) -> None:
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def test_password_is_encrypted_and_never_returned_publicly(self) -> None:
        public = git_proxy.update_proxy_config(
            {
                "enabled": True,
                "host": "proxy.example.com",
                "port": 7890,
                "username": "git-user",
                "password": "secret:value",
            }
        )
        self.assertTrue(public["password_configured"])
        self.assertNotIn("password", public)
        environment = git_proxy.git_proxy_environment()
        self.assertEqual(
            environment["HTTPS_PROXY"],
            "http://git-user:secret%3Avalue@proxy.example.com:7890",
        )
        stored = git_proxy.PROXY_CONFIG_PATH.read_text(encoding="utf-8")
        self.assertNotIn("secret:value", stored)
        self.assertNotIn("secret%3Avalue", stored)

    def test_blank_password_preserves_existing_and_clear_removes_it(self) -> None:
        git_proxy.update_proxy_config(
            {
                "enabled": True,
                "host": "127.0.0.1",
                "port": 7890,
                "username": "user",
                "password": "secret",
            }
        )
        preserved = git_proxy.update_proxy_config(
            {
                "enabled": True,
                "host": "127.0.0.1",
                "port": 8080,
                "username": "user",
                "password": "",
            }
        )
        self.assertTrue(preserved["password_configured"])

        cleared = git_proxy.update_proxy_config(
            {
                "enabled": True,
                "host": "127.0.0.1",
                "port": 8080,
                "username": "user",
                "clear_password": True,
            }
        )
        self.assertFalse(cleared["password_configured"])


if __name__ == "__main__":
    unittest.main()
