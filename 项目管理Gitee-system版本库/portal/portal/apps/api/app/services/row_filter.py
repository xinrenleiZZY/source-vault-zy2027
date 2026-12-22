"""接口返回行的展平与日期筛选（近 N 天）。"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Optional

DATE_FIELD_HINTS = (
    "create_time", "creator_time", "audit_time", "update_time", "gmt_create",
    "created_at", "create_date", "plan_time", "purchase_time", "date",
)


def flatten_rows(value):
    """把 {list:[分组]} / {items:[...]} 等结构展开成行。"""
    if isinstance(value, list):
        for item in value:
            yield from flatten_rows(item)
    elif isinstance(value, dict):
        nested_key = None
        for key in ("list", "items", "records", "rows", "data", "listData", "detailList"):
            nested = value.get(key)
            if isinstance(nested, list):
                nested_key = key
                break
        if nested_key:
            # 分组行本身可能带 create_time/id 等字段，必须保留（采购计划就是这种结构）
            if any(not isinstance(v, (list, dict)) for v in value.values()):
                yield value
            yield from flatten_rows(value[nested_key])
        else:
            yield value


def parse_row_date(value):
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value).date()
        except Exception:
            return None
    text = str(value or "")
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def filter_recent_rows(data, days: int, date_field: Optional[str] = None):
    rows = list(flatten_rows(data))
    if not rows:
        return rows, {"field": None, "days": days, "total": 0, "matched": 0}

    def has_dates(key: str) -> bool:
        return any(parse_row_date(row.get(key)) is not None for row in rows[:30])

    # 模型可能把接口参数名（如 creator_time）当返回字段名；
    # 必须校验字段真实存在且可解析，否则自动回退到 create_time 等候选字段。
    field = date_field if date_field and has_dates(date_field) else None
    if not field:
        for candidate in DATE_FIELD_HINTS:
            if has_dates(candidate):
                field = candidate
                break
    if not field:
        for row in rows[:30]:
            for key, value in row.items():
                if any(k in key.lower() for k in ("date", "time")) and parse_row_date(value):
                    field = key
                    break
            if field:
                break
    if not field:
        return rows, {"field": None, "days": days, "total": len(rows), "matched": 0}

    cutoff = date.today() - timedelta(days=max(1, days) - 1)
    matched = [
        row for row in rows
        if (parsed := parse_row_date(row.get(field))) and parsed >= cutoff
    ]
    return matched, {
        "field": field,
        "days": days,
        "cutoff": cutoff.isoformat(),
        "total": len(rows),
        "matched": len(matched),
    }
