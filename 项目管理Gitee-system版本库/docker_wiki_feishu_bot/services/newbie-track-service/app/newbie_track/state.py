# -*- coding: utf-8 -*-
"""持久化状态：已发提醒标记 + 带教待确认单 + 已处理消息。原子写。"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path


class StateStore:
    def __init__(self, path, persist: bool = True):
        self.path = Path(path)
        self.persist = persist
        self.data = {"slots": {}, "asks": {}, "seen": []}
        self.load()

    # ---------- 读写 ----------
    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for key in ("slots", "asks", "seen"):
            if key in raw:
                self.data[key] = raw[key]
        if not isinstance(self.data["seen"], list):
            self.data["seen"] = list(self.data["seen"] or [])

    def save(self) -> None:
        if not self.persist:
            return
        self.prune()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    # ---------- 过期清理 ----------
    def prune(self, keep_days: int = 7, today: date | None = None) -> int:
        """丢弃 keep_days 天前的已过期单与槽位标记，避免状态只增不减。"""
        base = today or date.today()
        cutoff = base - timedelta(days=keep_days)
        removed = 0
        for store_name, splitter in (("asks", ":"), ("slots", "|")):
            bucket = self.data.get(store_name) or {}
            for key in list(bucket):
                try:
                    day = date.fromisoformat(str(key).split(splitter, 1)[0])
                except ValueError:
                    continue
                if day >= cutoff:
                    continue
                bucket.pop(key, None)
                removed += 1
        return removed

    # ---------- 槽位（按天 + 时间点去重）----------
    @property
    def slots(self) -> dict:
        return self.data["slots"]

    def slot_tokens(self, key: str) -> set[str]:
        return set(self.data["slots"].get(key, []))

    def add_token(self, key: str, token: str) -> None:
        tokens = self.data["slots"].setdefault(key, [])
        if token not in tokens:
            tokens.append(token)

    # ---------- 带教单 ----------
    @property
    def asks(self) -> dict:
        return self.data["asks"]

    def seen_message(self, msg_id: str | None) -> bool:
        return bool(msg_id) and msg_id in self.data["seen"]

    def mark_seen(self, msg_id: str | None) -> None:
        if msg_id and msg_id not in self.data["seen"]:
            self.data["seen"].append(msg_id)
            self.data["seen"] = self.data["seen"][-2000:]

    def unsee(self, msg_ids) -> int:
        """补跑用：把指定消息从已读里摘掉，允许重新解析。"""
        drop = {m for m in (msg_ids or []) if m}
        if not drop:
            return 0
        before = len(self.data["seen"])
        self.data["seen"] = [m for m in self.data["seen"] if m not in drop]
        return before - len(self.data["seen"])
