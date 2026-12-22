# -*- coding: utf-8 -*-
"""进程内调度：7 个业务时间点 + 回执轮询 + 填表实时建单。

设计：每 NEWBIE_TRACK_TICK 秒醒一次，命中时间点就跑对应 slot。
重复调用不会重复发消息 —— Engine 内部按「日期+时间点+收件人」去重。
"""
from __future__ import annotations

import logging
import os
import threading

from .newbie_track.timeutil import now_local
from .runtime import get_engine

log = logging.getLogger("newbie_track.scheduler")

SLOTS = ("17:00", "17:30", "17:50", "18:00", "09:00", "09:30", "10:00")
TICK_SECONDS = float(os.environ.get("NEWBIE_TRACK_TICK", "20"))


class Scheduler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="newbie-track-scheduler")
        self._stop_event = threading.Event()
        self.last_tick = ""
        self.last_slot = ""
        self.last_error = ""
        self.slot_runs = 0
        self.reply_total = 0
        self.ask_total = 0

    def stop(self) -> None:
        self._stop_event.set()

    def tick(self) -> None:
        now = now_local()
        self.last_tick = now.strftime("%Y-%m-%d %H:%M:%S")
        hhmm = now.strftime("%H:%M")
        engine = get_engine()
        if hhmm in SLOTS:
            engine.run_slot(hhmm, at=now)
            self.last_slot = hhmm
            self.slot_runs += 1
        self.reply_total += engine.drain_replies()
        self.ask_total += len(engine.sync_asks(at=now))

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.tick()
                self.last_error = ""
            except Exception as exc:  # 单次失败不能杀死调度线程
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.exception("调度 tick 失败")
            self._stop_event.wait(TICK_SECONDS)

    def snapshot(self) -> dict:
        return {
            "alive": self.is_alive(),
            "tick_seconds": TICK_SECONDS,
            "slots": list(SLOTS),
            "last_tick": self.last_tick,
            "last_slot": self.last_slot,
            "slot_runs": self.slot_runs,
            "reply_total": self.reply_total,
            "ask_total": self.ask_total,
            "last_error": self.last_error,
        }
