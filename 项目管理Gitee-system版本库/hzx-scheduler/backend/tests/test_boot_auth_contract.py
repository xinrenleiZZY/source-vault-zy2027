"""启动动画、SSO 路径和 OpenAPI 契约测试。"""
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app import security
from app.auth import safe_internal_path
from app.boot_config import BootStore, DEFAULTS


class BootConfigTest(unittest.TestCase):
    def test_defaults_and_normalization(self):
        with tempfile.TemporaryDirectory() as directory:
            store = BootStore(directory)
            self.assertEqual(store.load(), DEFAULTS)
            saved = store.save(
                {
                    "enabled": "true",
                    "mode": "session",
                    "style": "light",
                    "allowSkip": "false",
                    "unknown": "discard",
                }
            )
            self.assertTrue(saved["enabled"])
            self.assertEqual(saved["mode"], "session")
            self.assertEqual(saved["style"], "light")
            self.assertFalse(saved["allowSkip"])
            self.assertNotIn("unknown", saved)


class SsoPathTest(unittest.TestCase):
    def test_only_internal_paths_are_accepted(self):
        self.assertEqual(safe_internal_path("/tasks"), "/tasks")
        self.assertEqual(safe_internal_path("//evil.example"), "/")
        self.assertEqual(safe_internal_path("https://evil.example"), "/")
        self.assertEqual(safe_internal_path(r"/\evil.example"), "/")


class OpenApiContractTest(unittest.TestCase):
    def test_task_api_has_cookie_security_and_chinese_metadata(self):
        from app.main import app

        schema = app.openapi()
        operation = schema["paths"]["/api/tasks"]["get"]
        self.assertEqual(operation["summary"], "查询任务列表")
        self.assertEqual(operation["tags"], ["任务管理"])
        self.assertEqual(operation["security"], [{"sessionCookie": []}])
        self.assertIn("sessionCookie", schema["components"]["securitySchemes"])
        self.assertNotIn("security", schema["paths"]["/api/health"]["get"])


class JwtVerificationTest(unittest.TestCase):
    def test_rs256_claims_are_verified(self):
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token = jwt.encode(
            {
                "iss": "portal",
                "aud": "portal",
                "sub": "tester",
                "uid": 1001,
                "tid": 1,
                "sid": "session",
                "pv": 1,
                "jti": "token-id",
                "iat": 1700000000,
                "exp": 4102444800,
            },
            private_key,
            algorithm="RS256",
            headers={"kid": "test-key"},
        )
        fake_client = SimpleNamespace(
            get_signing_key_from_jwt=lambda _token: SimpleNamespace(
                key=private_key.public_key()
            )
        )
        with patch.object(security, "_jwks_client", fake_client):
            payload = security.verify_portal_token(token)
        self.assertEqual(payload["uid"], 1001)
        self.assertEqual(payload["tid"], 1)


if __name__ == "__main__":
    unittest.main()
