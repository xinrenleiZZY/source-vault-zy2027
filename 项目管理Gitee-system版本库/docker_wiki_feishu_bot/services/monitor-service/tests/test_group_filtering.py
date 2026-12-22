"""群监控白名单展示过滤测试。"""
from __future__ import annotations

import json
from pathlib import Path

from app import api

ALLOWED = [
    "oc_c2c75e1c5cdfe176de72fcfb5a9f52b8",
    "oc_575b6f7b2c88e363a7840e63e0a2d034",
]


def test_logs_and_groups_only_return_allowed_chats(monkeypatch, tmp_path: Path) -> None:
    settings_file = tmp_path / "settings.json"
    monitor_log = tmp_path / "monitor_logs.jsonl"
    settings_file.write_text(
        json.dumps({"allowed_chat_ids": ALLOWED}, ensure_ascii=False),
        encoding="utf-8",
    )
    entries = [
        {"type": "message_received", "chat_id": ALLOWED[0], "product_count": 1, "_ts": "2026-12-10 10:00:00"},
        {"type": "message_received", "chat_id": "oc_old_group", "product_count": 9, "_ts": "2026-12-10 09:00:00"},
        {"type": "daemon_start", "chat_id": "system", "msg": "启动", "_ts": "2026-12-10 08:00:00"},
        {"type": "process_complete", "chat_id": ALLOWED[1], "total": 3, "_ts": "2026-12-10 11:00:00"},
    ]
    monitor_log.write_text(
        "\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "SETTINGS_FILE", settings_file)
    monkeypatch.setattr(api, "MONITOR_LOG", monitor_log)

    logs = api.get_monitor_logs(limit=10)
    assert [item["chat_id"] for item in logs["logs"]] == [
        ALLOWED[1],
        "system",
        ALLOWED[0],
    ]

    groups = api.get_monitor_groups()
    assert groups["total_groups"] == 2
    assert {item["chat_id"] for item in groups["groups"]} == set(ALLOWED)
    assert {item["name"] for item in groups["groups"]} == {"测试", "亚马逊财务费用"}


def test_empty_allowed_list_uses_safe_defaults(monkeypatch, tmp_path: Path) -> None:
    settings_file = tmp_path / "settings.json"
    settings_file.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(api, "SETTINGS_FILE", settings_file)

    assert api._allowed_chat_ids({}) == set(ALLOWED)  # noqa: SLF001
