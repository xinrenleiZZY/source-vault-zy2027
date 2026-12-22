# -*- coding: utf-8 -*-
"""业务主流程：读表 -> 筛未开始且有 IT 对接人 -> 解析 @ 对象 -> 发群 -> 记状态。"""
from __future__ import annotations

import datetime
import hashlib
from pathlib import Path

from .feishu import Feishu
from .match import Resolver
from .message import render
from .state import StateStore


class Reminder:
    def __init__(self, cfg: dict, feishu: Feishu):
        self.cfg = cfg
        self.feishu = feishu
        self.state_path = Path(cfg.get("state_path") or "data/state.json")
        self.store = StateStore(self.state_path)

    # ---------- 数据 ----------
    def _source(self) -> dict:
        return self.cfg["source"]

    def _fields(self) -> dict:
        return self.cfg["fields"]

    def _collect(self) -> tuple[list[dict], list[dict]]:
        f = self._fields()
        src = self._source()
        records = self.feishu.records(src["app_token"], src["table_id"])
        members = self.feishu.chat_members(self.cfg["notify"]["chat_id"])
        resolver = Resolver(members, self.cfg.get("noise_tokens") or [])

        grouped: dict[str, dict] = {}
        skipped_no_owner = 0
        for rec in records:
            fields = rec.get("fields") or {}
            if (fields.get(f["status"]) or "") != f["status_value"]:
                continue
            owners = [p for p in (fields.get(f["it_owner"]) or []) if (p.get("name") or "").strip()]
            if not owners:
                skipped_no_owner += 1
                continue
            for owner in owners:
                name = owner["name"]
                bucket = grouped.setdefault(name, {
                    "name": name,
                    "open_id": None,
                    "status": "missing",
                    "tasks": [],
                })
                bucket["tasks"].append({
                    "task_name": fields.get(f["task_name"]) or "",
                    "department": fields.get(f["department"]) or "",
                    "priority": fields.get(f["priority"]) or "",
                    "due": _date_text(fields.get(f["due_date"])),
                })

        for name, bucket in grouped.items():
            open_id, status = resolver.resolve(name)
            bucket["open_id"] = open_id
            bucket["status"] = status

        targets = sorted(grouped.values(), key=lambda t: t["name"])
        return targets, [{
            "records": len(records),
            "skipped_no_owner": skipped_no_owner,
            "unresolved": [t["name"] for t in targets if not t["open_id"]],
        }]

    # ---------- 对外 ----------
    def preview(self, day: str | None = None) -> dict:
        today = day or _today()
        targets, meta = self._collect()
        text = render(targets, today) if targets else ""
        return {
            "date": today,
            "target_count": len(targets),
            "task_count": sum(len(t["tasks"]) for t in targets),
            "targets": targets,
            "text": text,
            "meta": meta[0],
        }

    def run(self, force: bool = False) -> dict:
        today = _today()
        if self.cfg.get("skip_weekend") and datetime.date.today().weekday() >= 5:
            return {"sent": False, "reason": "weekend"}
        targets, meta = self._collect()
        if not targets:
            return {"sent": False, "reason": "no_targets", "meta": meta[0]}
        text = render(targets, today)
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
        state = self._load()
        if not force and state.get("last_date") == today and state.get("last_digest") == digest:
            return {"sent": False, "reason": "already_sent", "digest": digest}
        result = self.feishu.send_text(self.cfg["notify"]["chat_id"], text)
        state["last_date"] = today
        state["last_digest"] = digest
        state["last_sent_at"] = _now_text()
        state["last_message_id"] = result.get("message_id", "")
        state.setdefault("history", []).insert(0, {
            "at": state["last_sent_at"],
            "date": today,
            "targets": len(targets),
            "tasks": sum(len(t["tasks"]) for t in targets),
            "digest": digest,
            "message_id": state["last_message_id"],
        })
        state["history"] = state["history"][:30]
        self._save(state)
        return {"sent": True, "targets": len(targets), "text": text, "meta": meta[0]}

    def state(self) -> dict:
        state = self._load()
        return {
            "last_date": state.get("last_date"),
            "last_sent_at": state.get("last_sent_at"),
            "last_digest": state.get("last_digest"),
            "history": state.get("history") or [],
        }

    # ---------- 状态 ----------
    def _load(self) -> dict:
        return self.store.load()

    def _save(self, state: dict) -> None:
        self.store.save(state)


def _today() -> str:
    return datetime.date.today().strftime("%Y-%m-%d")


def _now_text() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _date_text(ms) -> str:
    if not ms:
        return ""
    try:
        return datetime.datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d")
    except Exception:
        return ""
