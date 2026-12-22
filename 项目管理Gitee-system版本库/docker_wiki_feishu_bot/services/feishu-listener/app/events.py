"""事件持久化和消息文本解析。"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ANSWER_LABELS = {
    "no_change": "不需要修改",
    "updated": "已修改",
}


def append_event(data_dir: Path, event: dict[str, Any]) -> None:
    """按天追加 JSONL 事件，不覆盖历史数据。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    event_day = datetime.fromisoformat(event["received_at"]).strftime("%Y%m%d")
    path = data_dir / f"events_{event_day}.jsonl"
    line = (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )
    fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def parse_message_text(content: str | None) -> str:
    if not content:
        return ""
    try:
        payload = json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return str(content).strip()
    if isinstance(payload, dict):
        text = payload.get("text")
        if isinstance(text, str):
            return text.strip()
    return ""


def classify_reply(text: str) -> str | None:
    # 飞书群消息会把 @ 用户转换为 @_user_1 等占位符，必须先移除。
    without_mentions = re.sub(r"@_user_\d+", "", text)
    normalized = "".join(without_mentions.split()).strip("，。！？!?,.：:")
    if normalized in {"不需要", "不需要修改", "无需修改"}:
        return "no_change"
    if normalized in {"已修改", "修改完成", "已经修改"}:
        return "updated"
    return None
