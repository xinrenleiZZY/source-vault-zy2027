"""飞书关键请求审计的离线测试，不访问飞书网络。"""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

_test_dir = tempfile.TemporaryDirectory()
os.environ["DATA_DIR"] = _test_dir.name

from app import feishu, request_audit  # noqa: E402


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class RequestAuditTest(unittest.TestCase):
    def setUp(self):
        try:
            os.remove(request_audit._audit_path())
        except FileNotFoundError:
            pass
        self.context_token = request_audit.set_request_context(
            task_id="task-001",
            task_name="测试任务",
            trigger="manual",
        )

    def tearDown(self):
        request_audit.reset_request_context(self.context_token)

    def _events(self):
        with open(request_audit._audit_path(), "r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def test_token_request_is_audited_without_secret(self):
        response = FakeResponse({"code": 0, "tenant_access_token": "token-value"})
        with patch("app.feishu.requests.post", return_value=response):
            ok, token = feishu.get_tenant_access_token("cli_test", "super-secret")

        self.assertTrue(ok)
        self.assertEqual(token, "token-value")
        events = self._events()
        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0]["endpoint"],
            "/open-apis/auth/v3/tenant_access_token/internal",
        )
        self.assertEqual(events[0]["task_id"], "task-001")
        raw = json.dumps(events, ensure_ascii=False)
        self.assertNotIn("super-secret", raw)
        self.assertNotIn("token-value", raw)

    def test_api_send_records_both_exact_endpoints(self):
        token_response = FakeResponse({"code": 0, "tenant_access_token": "token-value"})
        message_response = FakeResponse({"code": 0, "data": {"message_id": "om_test"}})
        with patch(
            "app.feishu.requests.post",
            side_effect=[token_response, message_response],
        ) as post:
            ok, message = feishu.api_send_text(
                chat_id="oc_test_chat",
                text="不进入审计的消息正文",
                app_id="cli_test",
                app_secret="super-secret",
            )

        self.assertTrue(ok, message)
        self.assertEqual(post.call_count, 2)
        events = self._events()
        self.assertEqual(len(events), 2)
        self.assertEqual(
            [item["endpoint"] for item in events],
            [
                "/open-apis/auth/v3/tenant_access_token/internal",
                "/open-apis/im/v1/messages?receive_id_type=chat_id",
            ],
        )
        self.assertTrue(all(item["ok"] for item in events))
        self.assertTrue(all(item["trigger"] == "manual" for item in events))
        raw = json.dumps(events, ensure_ascii=False)
        self.assertNotIn("super-secret", raw)
        self.assertNotIn("token-value", raw)
        self.assertNotIn("不进入审计的消息正文", raw)
        self.assertNotIn("oc_test_chat", raw)


if __name__ == "__main__":
    unittest.main()
