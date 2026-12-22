# -*- coding: utf-8 -*-
"""工作日历：周几上班 + 法定节假日 + 调休补班。"""
from __future__ import annotations

from datetime import date, timedelta

from .timeutil import parse_date


class WorkCalendar:
    def __init__(self, workdays=(0, 1, 2, 3, 4, 5), holidays=(), extra_workdays=()):
        # 0=周一 … 6=周日。默认周一到周六（与现有 cron '1-6' 对齐）。
        self.workdays = {int(x) for x in workdays}
        self.holidays = {parse_date(x) for x in holidays} - {None}
        self.extra = {parse_date(x) for x in extra_workdays} - {None}

    def is_workday(self, d: date) -> bool:
        if d in self.extra:
            return True
        if d in self.holidays:
            return False
        return d.weekday() in self.workdays

    def next_workday(self, d: date) -> date:
        cur = d + timedelta(days=1)
        for _ in range(370):
            if self.is_workday(cur):
                return cur
            cur += timedelta(days=1)
        raise RuntimeError("日历配置异常：找不到下一个工作日")

    def prev_workday(self, d: date) -> date:
        cur = d - timedelta(days=1)
        for _ in range(370):
            if self.is_workday(cur):
                return cur
            cur -= timedelta(days=1)
        raise RuntimeError("日历配置异常：找不到上一个工作日")
