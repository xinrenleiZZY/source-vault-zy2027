# -*- coding: utf-8 -*-
"""主流程单测：用假 Feishu，验证筛选、@ 解析、当天去重、无任务不发。不联网。"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.reminder.service import Reminder  # noqa: E402

CFG = {
    "source": {"app_token": "t", "table_id": "tbl", "table_name": "IT任务排期进度情况"},
    "notify": {"chat_id": "oc_x", "chat_name": "IT部"},
    "fields": {
        "task_name": "任务名称",
        "department": "部门",
        "priority": "优先级",
        "status": "状态",
        "status_value": "未开始",
        "it_owner": "IT对接人员",
        "due_date": "预计完成时间",
    },
    "noise_tokens": ["桓荣", "IT部", "IT助理", "A班", "B班"],
}


class FakeFeishu:
    def __init__(self, sent):
        self.sent = sent

    def records(self, app_token, table_id):
        return [
            {"fields": {"任务名称": "A任务", "部门": "财务部", "优先级": "P0", "状态": "未开始",
                        "IT对接人员": [{"name": "IT部A班-张莺弋", "id": "stale_1"}]}},
            {"fields": {"任务名称": "B任务", "部门": "产品开发部", "优先级": "P1", "状态": "未开始",
                        "IT对接人员": [{"name": "何敏", "id": "stale_2"}]}},
            {"fields": {"任务名称": "C任务", "部门": "采购部", "优先级": "P0", "状态": "未开始",
                        "IT对接人员": []}},
            {"fields": {"任务名称": "D任务", "状态": "已完成",
                        "IT对接人员": [{"name": "IT部A班-张莺弋", "id": "stale_1"}]}},
        ]

    def chat_members(self, chat_id):
        return [
            {"member_id": "ou_real_1", "name": "IT部A班-张莺弋"},
            {"member_id": "ou_real_2", "name": "IT部B班-何敏"},
        ]

    def send_text(self, chat_id, text):
        self.sent.append(text)
        return {"message_id": f"om_{len(self.sent)}"}


def _reminder(sent):
    tmp = Path(tempfile.mkdtemp())
    cfg = json.loads(json.dumps(CFG))
    cfg["state_path"] = str(tmp / "state.json")
    return Reminder(cfg, FakeFeishu(sent))


def test_run_sends_once_then_dedupes():
    sent: list[str] = []
    reminder = _reminder(sent)
    first = reminder.run()
    assert first["sent"] is True
    assert len(sent) == 1
    text = sent[0]
    assert '<at user_id="ou_real_1">' in text
    assert '<at user_id="ou_real_2">' in text
    assert "C任务" not in text  # 无 IT 人员 -> 跳过
    assert "D任务" not in text  # 已完成 -> 跳过
    second = reminder.run()
    assert second["sent"] is False and second["reason"] == "already_sent"
    assert len(sent) == 1
    forced = reminder.run(force=True)
    assert forced["sent"] is True and len(sent) == 2


def test_no_targets_sends_nothing():
    sent: list[str] = []
    reminder = _reminder(sent)
    reminder.feishu.records = lambda a, t: []
    result = reminder.run()
    assert result == {"sent": False, "reason": "no_targets", "meta": result["meta"]}
    assert sent == []
