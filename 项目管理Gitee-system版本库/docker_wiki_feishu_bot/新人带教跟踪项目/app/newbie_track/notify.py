# -*- coding: utf-8 -*-
"""消息出口：控制台 / JSONL（交给调度器发群）/ 组合。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .timeutil import now_local


@dataclass
class OutboundMessage:
    text: str
    mentions: list[str] = field(default_factory=list)
    kind: str = "notice"
    meta: dict = field(default_factory=dict)


class Notifier:
    def send(self, msg: OutboundMessage) -> bool:
        raise NotImplementedError


class ConsoleNotifier(Notifier):
    def send(self, msg: OutboundMessage) -> bool:
        mention = " ".join(f"@{m}" for m in msg.mentions)
        print(f"[{msg.kind}] {mention}\n{msg.text}\n")
        return True


class DryRunNotifier(ConsoleNotifier):
    """只打印不落盘，也不写状态（由 StateStore(persist=False) 保证）。"""


class JsonlNotifier(Notifier):
    """每条消息追加成一行 JSON，供调度系统读取后真正发群。"""

    def __init__(self, path):
        self.path = Path(path)

    def send(self, msg: OutboundMessage) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": now_local().isoformat(timespec="seconds"),
            "kind": msg.kind,
            "mentions": msg.mentions,
            "text": msg.text,
            "meta": msg.meta,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True


class FanoutNotifier(Notifier):
    def __init__(self, *notifiers):
        self.notifiers = notifiers

    def send(self, msg: OutboundMessage) -> bool:
        ok = False
        for n in self.notifiers:
            ok = n.send(msg) or ok
        return ok
