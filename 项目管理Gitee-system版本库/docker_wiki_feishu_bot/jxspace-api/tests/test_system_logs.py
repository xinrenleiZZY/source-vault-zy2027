import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import system_logs


class FakeLogRuntime:
    def system_logs(self, *, tail: int = 250):
        return {
            "project": "demo",
            "containers": [
                {
                    "name": "jxspace-api",
                    "service": "jxspace-api",
                    "status": "running",
                    "image": "api:latest",
                    "logs": (
                        "2026-12-22T09:00:00.000000000Z "
                        'INFO: 172.25.0.1:1 - "POST /api/plugin-intake/upload?token=secret123 HTTP/1.1" 200 OK\n'
                        "2026-12-22T09:00:01.000000000Z "
                        'INFO: 172.25.0.1:2 - "GET /api/product-category-sync/status HTTP/1.1" 200 OK\n'
                        "2026-12-22T09:00:02.000000000Z "
                        'ERROR: Authorization: Bearer abc.def.ghi\n'
                        "2026-12-22T09:00:03.000000000Z "
                        'INFO: 172.25.0.1:3 - "GET /api/health HTTP/1.1" 200 OK\n'
                    ),
                },
                {
                    "name": "jxspace-web",
                    "service": "jxspace-web",
                    "status": "running",
                    "image": "web:latest",
                    "logs": (
                        "2026-12-22T09:00:04.000000000Z "
                        "Failed to proxy /api/modules ECONNREFUSED\n"
                    ),
                },
                {
                    "name": "plugin-agent",
                    "service": "plugin-agent",
                    "status": "running",
                    "image": "agent:latest",
                    "logs": (
                        "2026-12-22T09:00:05.000000000Z "
                        "[plugin-build plugin=demo release=1.0.0] 开始构建镜像\n"
                    ),
                },
                {
                    "name": "monitor-service",
                    "service": "monitor-service",
                    "status": "exited",
                    "image": "monitor:latest",
                    "logs": (
                        "2026-12-22T09:00:06.000000000Z "
                        "monitor worker ready\n"
                    ),
                },
            ],
        }


class SystemLogsTests(unittest.TestCase):
    def test_collects_categories_redacts_secrets_and_filters(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            events = Path(temp_name) / "logs" / "system-events.jsonl"
            release_document = {
                "releases": {
                    "demo": [
                        {
                            "release_id": "1.0.0-demo",
                            "version": "1.0.0",
                            "created_at": "2026-12-22T09:01:00+00:00",
                            "published_by": {
                                "display_name": "测试用户",
                            },
                            "error": "",
                        },
                        {
                            "release_id": "1.0.1-demo",
                            "version": "1.0.1",
                            "created_at": "2026-12-22T09:02:00+00:00",
                            "published_at": "2026-12-22T09:02:00+00:00",
                            "published_by": {
                                "display_name": "测试用户",
                            },
                            "error": "镜像构建失败",
                        },
                    ]
                }
            }
            with (
                patch.object(system_logs, "EVENTS_PATH", events),
                patch.object(
                    system_logs,
                    "read_registry_document",
                    return_value=release_document,
                ),
            ):
                system_logs.record_system_event(
                    "upload",
                    "info",
                    "插件上传导入成功：demo",
                    source="jxspace-api",
                    actor="测试用户",
                )
                result = system_logs.collect_system_logs(
                    runtime=FakeLogRuntime(),
                    limit=200,
                )

        messages = "\n".join(item["message"] for item in result["entries"])
        categories = {
            item["category"] for item in result["entries"]
        }
        self.assertIn("upload", categories)
        self.assertIn("api", categories)
        self.assertIn("proxy", categories)
        self.assertIn("build", categories)
        self.assertIn("container", categories)
        self.assertIn("release", categories)
        self.assertNotIn("secret123", messages)
        self.assertNotIn("abc.def.ghi", messages)
        self.assertNotIn("/api/health", messages)
        self.assertIn("插件上传导入成功", messages)
        self.assertIn("发布失败", messages)
        self.assertEqual(
            len(result["containers"]),
            4,
        )

        with (
            patch.object(system_logs, "EVENTS_PATH", events),
            patch.object(
                system_logs,
                "read_registry_document",
                return_value=release_document,
            ),
        ):
            upload_only = system_logs.collect_system_logs(
                runtime=FakeLogRuntime(),
                category="upload",
            )
            api_page = system_logs.collect_system_logs(
                runtime=FakeLogRuntime(),
                source="jxspace-api",
                limit=2,
                offset=2,
            )
        self.assertTrue(upload_only["entries"])
        self.assertTrue(
            all(
                item["category"] == "upload"
                for item in upload_only["entries"]
            )
        )
        self.assertEqual(api_page["page"], 2)
        self.assertEqual(api_page["page_size"], 2)
        self.assertLessEqual(len(api_page["entries"]), 2)
        self.assertTrue(
            all(
                item["source"] == "jxspace-api"
                for item in api_page["entries"]
            )
        )

    def test_stored_event_is_valid_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            events = Path(temp_name) / "system-events.jsonl"
            with patch.object(system_logs, "EVENTS_PATH", events):
                system_logs.record_system_event(
                    "build",
                    "error",
                    "镜像构建失败",
                    source="plugin-agent",
                    plugin_id="demo",
                )
            payload = json.loads(events.read_text(encoding="utf-8"))
        self.assertEqual(payload["category"], "build")
        self.assertEqual(payload["plugin_id"], "demo")


if __name__ == "__main__":
    unittest.main()
