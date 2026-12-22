"""周期换算（纯函数，无 IO）。

口径（设计方案 §5.1）：
1. **取值窗口** = 周一~周日（`WEEK_SPAN_DAYS`）——含周日，故调休上班的周日记录也能进汇总；
2. **归属月** = 窗口内**周一~周六**（`MONTH_OWNER_SPAN`）天数更多的月；平手归上周一所在月。
   判定用 6 天、展示用 7 天，**故意分开**：这样周序号不会位移，汇总表已有的行仍能被覆盖；
3. **编号** = 在归属月内，把"归属本月的周"按时间先后**连续编号、不跳号**。
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta

from config import MONTH_OWNER_SPAN, PERIOD_RE_PATTERN, WEEK_SPAN_DAYS
from models import PeriodKey

_CN_DIGITS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


def week_no_from_text(text: str) -> int | None:
    """从表内周期文本里取出周序号（兼容中文与阿拉伯数字）。

    Args:
        text: 单元格原文，如 `第一周（5-10）` 或 `第2周`。

    Returns:
        周序号；解析不出返回 None。
    """
    matched = re.search(PERIOD_RE_PATTERN, text or "")
    if matched is None:
        return None
    token = matched.group(1)
    if token.isdigit():
        return int(token)
    if token.startswith("十"):
        head, _, tail = token.partition("十")
        tens = _CN_DIGITS.get(head, 1) if head else 1
        return tens * 10 + (_CN_DIGITS.get(tail, 0) if tail else 0)
    if token.endswith("十"):
        return _CN_DIGITS.get(token[:-1], 0) * 10
    return _CN_DIGITS.get(token)


def week_range(day: date) -> tuple[date, date]:
    """该日期所在周的取值窗口。

    Args:
        day: 任意日期。

    Returns:
        `(周一, 周日)`。
    """
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=WEEK_SPAN_DAYS - 1)


def last_week_range(today: date) -> tuple[date, date]:
    """上一个完整周。

    Args:
        today: 触发日。

    Returns:
        `(上周一, 上周日)`。
    """
    return week_range(today - timedelta(days=7))


def owner_month(monday: date) -> tuple[int, int]:
    """该周归属的月份。

    Args:
        monday: 该周周一。

    Returns:
        `(年, 月)`；区间天数平手时归周一所在月。
    """
    counts: Counter[tuple[int, int]] = Counter()
    for offset in range(MONTH_OWNER_SPAN):
        day = monday + timedelta(days=offset)
        counts[(day.year, day.month)] += 1
    monday_month = (monday.year, monday.month)
    return max(counts, key=lambda key: (counts[key], key == monday_month))


def month_anchor(year: int, month: int) -> date:
    """该月编号的起算周。

    Args:
        year: 年。
        month: 月。

    Returns:
        `该月 1 日所在自然周的周一`（可能落在上月）。
    """
    first = date(year, month, 1)
    return first - timedelta(days=first.weekday())


def period_of(monday: date) -> PeriodKey:
    """把一个周一换算成统计周期。

    Args:
        monday: 该周周一。

    Returns:
        `PeriodKey`（归属年/月 + 月内连续周序号 + 统计区间）。
    """
    year, month = owner_month(monday)
    owner = (year, month)
    cursor = month_anchor(year, month)
    week_no = 0
    while cursor <= monday:
        if owner_month(cursor) == owner:
            week_no += 1
        cursor += timedelta(days=7)
    return PeriodKey(
        year=year,
        month=month,
        week_no=week_no,
        start=monday,
        end=monday + timedelta(days=WEEK_SPAN_DAYS - 1),
    )
