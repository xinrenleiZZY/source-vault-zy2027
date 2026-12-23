"""模块模板的脱网接口测试。"""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.main import app
from fastapi.testclient import TestClient


class TemplateApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_without_database(self) -> None:
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["database"], "disabled")

    def test_meta_matches_manifest(self) -> None:
        response = self.client.get("/meta")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], "example-alert")
        self.assertEqual(response.json()["menu"][0]["path"], "/example-alert")

    def test_business_api_requires_configured_token(self) -> None:
        with patch.dict(
            os.environ,
            {"MODULE_SERVICE_TOKEN": "template-test-token"},
            clear=False,
        ):
            denied = self.client.get("/api/example-alert/hello")
            allowed = self.client.get(
                "/api/example-alert/hello",
                headers={"Authorization": "Bearer template-test-token"},
            )

        self.assertEqual(denied.status_code, 401)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["module"], "example-alert")


if __name__ == "__main__":
    unittest.main()
