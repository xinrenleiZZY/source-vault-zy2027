# -*- coding: utf-8 -*-
"""进程内每日调度：每天 10:00 触发一次；重复 tick 由状态去重兜住。"""
from __future__ import annotations

import datetime
import logging
import os
import threading

from .runtime import get_reminder

log = logging.getLogger("it_task_remind.scheduler")

SLOT = (os.getenv("IT_REMIND_SLOT") or "10:00").strip()
TICK_SECONDS = float(os.getenv("IT_REMIND_TICK", "30"))
MAX_ATTEMPTS = int(os.getenv("IT_REMIND_MAX_ATTEMPTS", "3"))


class Scheduler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="it-task-remind-scheduler")
        self._stop_event = threading.Event()
        self.last_tick = ""
        self.last_slot = ""
        self.last_result: dict = {}
        self.last_error = ""
        self._attempt_day = ""
        self._attempts = 0

    def stop(self) -> None:
        self._stop_event.set()

    def tick(self) -> None:
        now = datetime.datetime.now()
        self.last_tick = now.strftime("%Y-%m-%d %H:%M:%S")
        if now.strftime("%H:%M") != SLOT:
            return
        day = now.strftime("%Y-%m-%d")
        if day != self._attempt_day:
            self._attempt_day = day
            self._attempts = 0
        if self._attempts >= MAX_ATTEMPTS:
            return
        self._attempts += 1
        reminder = get_reminder()
        self.last_result = reminder.run()
        self.last_slot = self.last_tick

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
            "enabled": True,
            "alive": self.is_alive(),
            "slot": SLOT,
            "tick_seconds": TICK_SECONDS,
            "max_attempts": MAX_ATTEMPTS,
            "attempts_today": self._attempts,
            "last_tick": self.last_tick,
            "last_slot": self.last_slot,
            "last_result": self.last_result,
            "last_error": self.last_error,
        }
