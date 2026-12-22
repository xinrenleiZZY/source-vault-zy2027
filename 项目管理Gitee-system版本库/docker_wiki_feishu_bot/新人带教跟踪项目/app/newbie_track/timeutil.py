# -*- coding: utf-8 -*-
"""时间工具：统一 Asia/Shanghai（固定 +08:00，避免 Windows 缺 tzdata）。"""
from __future__ import annotations

from datetime import date, datetime, timezone, timedelta

TZ = timezone(timedelta(hours=8))


def now_local() -> datetime:
    return datetime.now(TZ)


def parse_dt(value) -> datetime:
    """接受 datetime / '2026-12-01 17:30' / ISO 带时区；无时区按 +08:00。"""
    if isinstance(value, datetime):
        dt = value
    else:
        s = str(value).strip().replace("T", " ")
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def parse_date(value) -> date | None:
    """接受 date/datetime / '2025.11.25' / '2025/11/25' / '2025年11月25日' / Excel 序列号。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and 20000 < value < 80000:
        return date(1899, 12, 30) + timedelta(days=int(value))
    s = str(value or "").strip()
    if not s:
        return None
    try:
        num = float(s)
    except ValueError:
        num = None
    if num is not None and 20000 < num < 80000:
        return date(1899, 12, 30) + timedelta(days=int(num))
    s = s.replace("年", "-").replace("月", "-").replace("日", "")
    s = s.replace("/", "-").replace(".", "-")
    parts = [p for p in s.split("-") if p.strip()]
    if len(parts) < 3:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


def fmt_date(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def fmt_md(d: date) -> str:
    return d.strftime("%m-%d")
