# -*- coding: utf-8 -*-
"""核心流程：任务分配核对(17:00)、催填(17:30/17:50/18:00)、带教复核(次日 9:00/9:30/10:00)。"""
from __future__ import annotations

import re
import time
from datetime import date

from . import messages as M
from .notify import OutboundMessage
from .timeutil import fmt_date, fmt_md, now_local, parse_dt
from .validation import Report, validate, norm_name

FILL_SLOTS = ("17:00", "17:30", "17:50", "18:00")
MENTOR_SLOTS = ("09:00", "09:30", "10:00")

_MENTION_RE = re.compile(r"@_user_\d+|@_all\b")
_SPLIT_RE = re.compile(r"[\s,，、;；]+")


def clean_text(text) -> str:
    """去掉飞书 @ 占位符（@_user_1）、全角空格与全角 1。"""
    s = _MENTION_RE.sub(" ", str(text or ""))
    s = s.replace("\u3000", " ").replace("\uff11", "1")
    return " ".join(s.split())


def parse_reply_text(text) -> tuple[bool, list[str]]:
    """「1」→ (True, [])；「1 张三」「@_user_1 1张三、李四」→ (True, [张三, 李四])。"""
    s = clean_text(text).lstrip("：:，,、.。 ")
    if not s.startswith("1"):
        return False, []
    rest = s[1:].strip().lstrip("：:，,、.。 ")
    if not rest:
        return True, []
    return True, [p for p in _SPLIT_RE.split(rest) if p]


class Engine:
    def __init__(self, cfg, store, table, plans, notifier, calendar=None):
        self.cfg = cfg
        self.store = store
        self.table = table
        self.plans = plans
        self.notifier = notifier
        self.cal = calendar or cfg.calendar()
        self.reply_reader = None
        self._last_sync = 0.0

    def drain_replies(self) -> int:
        """发任何提醒前先把群里的「1」消费掉，避免追着已确认的人催。"""
        reader = getattr(self, "reply_reader", None)
        if reader is None:
            return 0
        try:
            return reader.poll()
        except Exception as exc:  # 拉消息失败不能连带阻断发提醒
            print(f"[warn] 消费回执失败：{exc}")
            return 0

    # ---------- 入口 ----------
    def run_slot(self, slot: str, at=None) -> list[OutboundMessage]:
        now = parse_dt(at) if at else now_local()
        if not self.cal.is_workday(now.date()):
            return []
        if slot in FILL_SLOTS:
            return self._fill_slot(slot, now)
        if slot in MENTOR_SLOTS:
            return self._mentor_slot(slot, now)
        raise ValueError(f"未知时间点：{slot}")

    def sync_asks(self, at=None, min_interval: float = 60.0) -> list[OutboundMessage]:
        """新人一填表就建单并 @ 带教；每个 tick 调，内部按 min_interval 限流。"""
        now = parse_dt(at) if at else now_local()
        if not self.cal.is_workday(now.date()):
            return []
        if min_interval and (time.monotonic() - self._last_sync) < min_interval:
            return []
        self._last_sync = time.monotonic()
        return self._sync_asks(self._report(now.date()), now)

    # ---------- 回执 ----------
    def handle_reply(self, sender, text, msg_id=None, at=None) -> list[OutboundMessage]:
        now = parse_dt(at) if at else now_local()
        if self.store.seen_message(msg_id):
            return []
        self.store.mark_seen(msg_id)
        is_one, names = parse_reply_text(text)
        if not is_one:
            self.store.save()
            return []

        pending_all = [a for a in self.store.asks.values()
                       if a["mentor"] == sender and not a.get("confirmed_at")]
        if not pending_all:
            self.store.save()
            return []

        latest = max((a.get("fill_date") or "") for a in pending_all)
        batch = [a for a in pending_all if (a.get("fill_date") or "") == latest]
        older = len(pending_all) - len(batch)

        mine = {norm_name(p.name) for p in self.cfg.newcomers if p.mentor == sender}
        others = {norm_name(p.name): p.mentor for p in self.cfg.newcomers
                  if p.mentor and p.mentor != sender}

        notes: list[str] = []
        if names:
            pending: list[dict] = []
            for name in names:
                key = norm_name(name)
                hits = [a for a in batch if norm_name(a["newcomer"]) == key]
                if hits:
                    pending.extend(a for a in hits if a not in pending)
                elif key in mine:
                    notes.append(f"{name} 今天还没有填报记录，无表可复核（已纳入催填）")
                elif key in others:
                    notes.append(f"{name} 不在你名下（带教：{others[key]}）")
                else:
                    notes.append(f"{name} 在名单里查不到，请核对姓名")
            if not pending:
                msg = M.need_code(sender, latest, notes)
                self.notifier.send(msg)
                self.store.save()
                return [msg]
        else:
            if not self.cfg.bare_one_confirms_all and len(batch) > 1:
                msg = M.need_code(sender, latest, ["当前有多个待确认新人，请回复「1 新人姓名」指定"])
                self.notifier.send(msg)
                self.store.save()
                return [msg]
            pending = batch

        late = any(a.get("escalated") for a in pending)
        for ask in pending:
            ask["confirmed_at"] = now.isoformat(timespec="seconds")
            ask["confirmed_by"] = sender
        self.store.save()
        if not self.cfg.ack_on_confirm:
            return []
        msg = M.ack(sender, latest, [a["newcomer"] for a in pending], notes, older, late)
        self.notifier.send(msg)
        return [msg]

    # ---------- 填报日 ----------
    def _fill_slot(self, slot: str, now) -> list[OutboundMessage]:
        self.drain_replies()
        day = now.date()
        key = f"{day}|{slot}"
        report = self._report(day)
        if slot == "17:00":
            return self._assign_check(report, now)

        msgs: list[OutboundMessage] = []
        sent = self.store.slot_tokens(key)
        if slot == "17:30":
            if report.missing and "group" not in sent:
                msg = M.first_remind(report.missing)
                if self._send(msg, key, "group"):
                    msgs.append(msg)
        elif slot == "17:50":
            if report.missing and "group" not in sent:
                msg = M.second_remind(report.missing)
                if self._send(msg, key, "group"):
                    msgs.append(msg)
        else:
            msgs.extend(self._sync_asks(report, now))
            if report.missing and "escalate" not in sent:
                msg = M.fill_escalate(report, self.cfg.supervisor)
                if self._send(msg, key, "escalate"):
                    msgs.append(msg)
        return msgs

    def _assign_check(self, report: Report, now) -> list[OutboundMessage]:
        """17:00：名单内有新人今天没有任务标注 → 只提醒带教核对是否漏分配。"""
        day = report.date
        grouped: dict[str, list[str]] = {}
        for st in report.statuses.values():
            if st.mentor and st.expected is None:
                grouped.setdefault(st.mentor, []).append(st.name)
        msgs = []
        for mentor, names in grouped.items():
            key = f"{day}|17:00|{mentor}"
            if "assign" in self.store.slot_tokens(key):
                continue
            msg = M.assign_check(mentor, names, day)
            if self._send(msg, key, "assign"):
                msgs.append(msg)
        return msgs

    def _sync_asks(self, report: Report, now) -> list[OutboundMessage]:
        """已填的新人建带教待确认单；按带教合并发一条。"""
        day = report.date
        unsent: dict[str, list] = {}
        for st in report.statuses.values():
            if st.rows <= 0:
                continue
            ask_id = f"{day.isoformat()}:{st.name}"
            ask = self.store.asks.get(ask_id)
            if ask is None:
                if not st.mentor:
                    continue
                ask = {
                    "id": ask_id, "newcomer": st.name, "mentor": st.mentor,
                    "fill_date": day.isoformat(), "rows": st.rows,
                    "created_at": now.isoformat(timespec="seconds"),
                    "ask_sent": False, "reminded": [], "escalated": False,
                    "confirmed_at": None, "confirmed_by": None,
                }
                self.store.asks[ask_id] = ask
            if not ask.get("ask_sent"):
                unsent.setdefault(ask["mentor"], []).append(ask)

        msgs = []
        for mentor, asks in unsent.items():
            msg = M.mentor_ask(mentor, asks, day)
            if self.notifier.send(msg):
                for ask in asks:
                    ask["ask_sent"] = True
                    ask["ask_sent_at"] = now.isoformat(timespec="seconds")
                self.store.save()
                msgs.append(msg)
        return msgs

    # ---------- 次日带教复核 ----------
    def _mentor_slot(self, slot: str, now) -> list[OutboundMessage]:
        self.drain_replies()
        day = now.date()
        prev = self.cal.prev_workday(day)
        pending = [a for a in self.store.asks.values()
                   if not a.get("confirmed_at") and a.get("fill_date") == fmt_date(prev)]
        if not pending:
            return []

        grouped: dict[str, list] = {}
        for ask in pending:
            grouped.setdefault(ask["mentor"], []).append(ask)

        msgs: list[OutboundMessage] = []
        if slot in ("09:00", "09:30"):
            for mentor, asks in grouped.items():
                todo = [a for a in asks if slot not in a.get("reminded", [])]
                if not todo:
                    continue
                fresh = [a for a in todo if not a.get("ask_sent")]
                if slot == "09:00" and fresh:
                    msg = M.mentor_ask(mentor, fresh, prev)
                    if self.notifier.send(msg):
                        for ask in fresh:
                            ask["ask_sent"] = True
                            ask["ask_sent_at"] = now.isoformat(timespec="seconds")
                            ask.setdefault("reminded", []).append(slot)
                        self.store.save()
                        msgs.append(msg)
                        todo = [a for a in todo if a not in fresh]
                if not todo:
                    continue
                msg = M.mentor_remind(mentor, todo, prev, slot)
                if self.notifier.send(msg):
                    for ask in todo:
                        ask.setdefault("reminded", []).append(slot)
                    self.store.save()
                    msgs.append(msg)
        else:
            key = f"{day}|{slot}"
            if "escalate" not in self.store.slot_tokens(key):
                msg = M.mentor_escalate(grouped, prev, now, self.cfg.supervisor)
                if self._send(msg, key, "escalate"):
                    for ask in pending:
                        ask["escalated"] = True
                    self.store.save()
                    msgs.append(msg)
        return msgs

    # ---------- 内部 ----------
    def _report(self, day: date) -> Report:
        rows = self.table.rows_on(day)
        return validate(rows, self.cfg, self.plans.on(day), day)

    def _send(self, msg: OutboundMessage, key: str, token: str) -> bool:
        if not self.notifier.send(msg):
            return False
        self.store.add_token(key, token)
        self.store.save()
        return True
