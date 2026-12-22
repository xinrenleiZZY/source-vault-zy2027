# -*- coding: utf-8 -*-
"""拉群消息、消费带教回执（按 msg_id 幂等）。"""
from __future__ import annotations

import json

from .engine import parse_reply_text
from .feishu_source import api
from .timeutil import now_local


def text_of(body) -> str:
    """飞书 body.content 是 JSON 字符串，取出 text 字段。"""
    if isinstance(body, dict):
        content = body.get("content")
    else:
        content = body
    if isinstance(content, dict):
        return str(content.get("text") or "")
    try:
        return str(json.loads(content or "{}").get("text") or "")
    except (TypeError, ValueError):
        return ""


class ReplyWatcher:
    """挂在 Engine 上；每个 tick 拉一次群消息并消费「1」。"""

    def __init__(self, engine, notifier, open_ids=None, page_size: int = 50,
                 max_pages: int = 20, lookback_hours: float = 26.0):
        self.engine = engine
        self.notifier = notifier
        self.chat_id = getattr(notifier, "chat_id", "") or ""
        self.open_ids = open_ids or {}
        self.page_size = page_size
        self.max_pages = max_pages
        self.lookback_hours = lookback_hours
        self.last_error = ""
        self.last_count = 0
        self.last_pages = 0
        self.last_ok_at = ""
        self.unknown_senders: list[dict] = []

    # ---------- 内部 ----------
    def _names_of(self, open_id: str) -> list[str]:
        return [n for n, oid in self.open_ids.items() if oid and oid == open_id]

    def _pick_name(self, open_id: str) -> str:
        names = self._names_of(open_id)
        if not names:
            return ""
        pending = {a["mentor"] for a in self.engine.store.asks.values()
                   if not a.get("confirmed_at")}
        for name in names:
            if name in pending:
                return name
        return names[0]

    def _token(self) -> str:
        try:
            return getattr(self.notifier, "_token", lambda: "")() or ""
        except Exception as exc:
            self.last_error = f"token: {type(exc).__name__}: {exc}"
            return ""

    def _page(self, token: str, page_token: str | None) -> dict:
        query = {"container_id_type": "chat", "container_id": self.chat_id,
                 "page_size": self.page_size, "sort_type": "ByCreateTimeDesc"}
        if page_token:
            query["page_token"] = page_token
        return api("GET", "/im/v1/messages", token, query=query)

    def _fetch(self) -> list[dict]:
        token = self._token()
        if not token or not self.chat_id:
            self.last_error = self.last_error or "缺少 token 或 chat_id"
            return []
        now_ts = now_local().timestamp()
        cutoff = now_ts - self.lookback_hours * 3600
        items: list[dict] = []
        page_token = None
        pages = 0
        while pages < self.max_pages:
            res = self._page(token, page_token)
            if res.get("code") != 0:
                self.last_error = f"{res.get('code')} {res.get('msg')}"
                break
            data = res.get("data") or {}
            batch = data.get("items") or []
            items.extend(batch)
            pages += 1
            page_token = data.get("page_token")
            if not batch or not page_token:
                break
            oldest = min((int(i.get("create_time") or 0) for i in batch), default=0)
            if oldest and oldest / 1000.0 < cutoff:
                break
        self.last_pages = pages
        self.last_count = len(items)
        if not self.last_error:
            self.last_ok_at = now_local().isoformat(timespec="seconds")
        return [i for i in items
                if int(i.get("create_time") or 0) / 1000.0 >= cutoff]

    # ---------- 对外 ----------
    def poll(self) -> int:
        """消费未处理回执，返回真正确认成功的条数。"""
        handled = 0
        for item in reversed(self._fetch()):
            sender = item.get("sender") or {}
            if sender.get("sender_type") != "user" or item.get("msg_type") != "text":
                continue
            mid = item.get("message_id")
            if self.engine.store.seen_message(mid):
                continue
            text = text_of(item.get("body"))
            is_one, _ = parse_reply_text(text)
            name = self._pick_name(sender.get("id", ""))
            if not is_one or not name:
                if is_one and not name:
                    self.unknown_senders.append(
                        {"id": (sender.get("id") or "")[:24], "text": text[:40],
                         "at": item.get("create_time")})
                    self.unknown_senders = self.unknown_senders[-10:]
                self.engine.store.mark_seen(mid)
                continue
            out = self.engine.handle_reply(name, text, msg_id=mid)
            if out:
                handled += 1
        self.engine.store.save()
        return handled

    def snapshot(self) -> dict:
        return {
            "chat_id": self.chat_id,
            "page_size": self.page_size,
            "lookback_hours": self.lookback_hours,
            "last_count": self.last_count,
            "last_pages": self.last_pages,
            "last_ok_at": self.last_ok_at,
            "last_error": self.last_error,
            "unknown_senders": self.unknown_senders,
            "open_ids": len(self.open_ids),
        }
