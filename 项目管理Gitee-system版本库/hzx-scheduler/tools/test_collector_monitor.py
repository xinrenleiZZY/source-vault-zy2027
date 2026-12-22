"""实时采集端的离线回归测试。"""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

_test_dir = tempfile.TemporaryDirectory()
os.environ["DATA_DIR"] = _test_dir.name
sys.path.insert(0, os.path.dirname(__file__))

import collector  # noqa: E402


def _heartbeat(agent_id, tag, request_id):
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    endpoint = "/open-apis/im/v1/messages?receive_id_type=chat_id"
    return {
        "type": "monitor",
        "agent_id": agent_id,
        "tag": tag,
        "hostname": tag,
        "primary_ip": "192.168.40.10",
        "heartbeat_interval": 10,
        "running": True,
        "bot_accounts": [
            {
                "name": "测试机器人",
                "app_id": "cli_test",
                "open_id": "",
            }
        ],
        "app_info": [{"app_name": "HZX-定时唤醒", "version": "V5.3.0"}],
        "instances": [
            {
                "key": "docker:" + agent_id,
                "kind": "docker",
                "name": "hzx-scheduler-app",
                "running": True,
            }
        ],
        "feishu_requests": [
            {
                "id": request_id,
                "called_at": now,
                "endpoint": endpoint,
                "app_id": "cli_test",
                "receive_id_type": "chat_id",
                "task_id": "task-001",
                "task_name": "测试任务",
                "trigger": "schedule",
                "ok": True,
                "status_code": 200,
                "response_code": 0,
            }
        ],
    }


class CollectorMonitorTest(unittest.TestCase):
    def setUp(self):
        collector.STATE = {"version": 2, "agents": {}, "events": [], "requests": []}

    def test_exact_message_request_and_cross_machine_duplicate(self):
        collector.process_heartbeat(_heartbeat("agent-a", "机器A", "request-a"), "127.0.0.1")
        collector.process_heartbeat(_heartbeat("agent-b", "机器B", "request-b"), "127.0.0.1")

        view = collector.build_monitor_view()
        self.assertEqual(view["summary"]["duplicate_request_groups"], 1)
        self.assertEqual(len(view["requests"]), 2)
        self.assertEqual(
            view["requests"][0]["endpoint"],
            "/open-apis/im/v1/messages?receive_id_type=chat_id",
        )
        group = view["duplicate_request_groups"][0]
        self.assertEqual(group["task_name"], "测试任务")
        self.assertEqual(
            {item["tag"] for item in group["agents"]},
            {"机器A", "机器B"},
        )

    def test_repeated_heartbeat_does_not_duplicate_request(self):
        payload = _heartbeat("agent-a", "机器A", "request-a")
        collector.process_heartbeat(payload, "127.0.0.1")
        collector.process_heartbeat(payload, "127.0.0.1")

        view = collector.build_monitor_view()
        self.assertEqual(len(view["requests"]), 1)


if __name__ == "__main__":
    unittest.main()
