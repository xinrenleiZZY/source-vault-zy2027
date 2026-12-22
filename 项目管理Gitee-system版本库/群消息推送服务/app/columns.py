"""列表数据的列定义、解析与严重度判定。

接口收到的是一份二维列表（或字典列表），列的顺序默认按“店铺绩效缺陷表”约定：

    0 店铺账号  1 运营  2 缺陷项  3 缺陷率  4 APR  5 状态/未决缺陷  6 费用

可以通过请求里的 `columns` 字段自定义列顺序与含义。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# 默认列定义：key 为内部字段名，aliases 用于字典行 / 自定义表头的识别
DEFAULT_COLUMNS: List[Dict[str, Any]] = [
    {
        "key": "account",
        "label": "店铺账号",
        "aliases": ["店铺", "子账号", "店铺账号", "账号", "account", "store", "shop"],
    },
    {
        "key": "operator",
        "label": "运营",
        "aliases": ["运营", "运营负责人", "负责人", "operator", "owner"],
    },
    {
        "key": "metric",
        "label": "缺陷项",
        "aliases": ["缺陷项", "缺陷类型", "指标", "考核项", "metric", "defect", "issue"],
    },
    {
        "key": "value",
        "label": "缺陷率",
        "aliases": ["缺陷率", "占比", "指标值", "数值", "value", "rate", "ratio"],
    },
    {
        "key": "apr",
        "label": "APR",
        "aliases": ["apr", "APR"],
    },
    {
        "key": "status",
        "label": "状态",
        "aliases": ["状态", "缺陷状态", "未决缺陷", "status", "detail"],
    },
    {
        "key": "fee",
        "label": "费用",
        "aliases": ["费用", "金额", "fee", "fees", "cost", "amount"],
    },
]

DEFAULT_KEYS: List[str] = [c["key"] for c in DEFAULT_COLUMNS]

# 特殊列：分组 / 标题 / 数值高亮，其余列作为“明细”平铺展示
GROUP_KEYS = ("account", "operator")
TITLE_KEYS = ("metric",)
VALUE_KEYS = ("value",)
DETAIL_KEYS = ("apr", "status", "fee")

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_OUTSTANDING_RE = re.compile(r"(\d+)\s*outstanding", re.IGNORECASE)

_GOOD_WORDS = (
    "no defects",
    "great job",
    "all defects resolved",
    "resolved",
    "无缺陷",
    "已解决",
    "全部解决",
)

SEVERITY_LABEL = {
    "high": "严重",
    "warn": "关注",
    "good": "正常",
    "unknown": "未知",
}


def normalize_columns(raw: Optional[List[Any]]) -> List[Dict[str, Any]]:
    """标准化调用方传入的列定义。

    支持三种写法：
    - 字符串列表：`["店铺", "运营", "缺陷项", "缺陷率"]`（按位置对应）
    - 对象列表：`[{"key": "account", "label": "店铺"}, ...]`
    - 不传：使用默认列顺序
    """
    if not raw:
        return [dict(c) for c in DEFAULT_COLUMNS]
    out: List[Dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict):
            key = str(item.get("key") or item.get("field") or "").strip()
            if not key:
                continue
            label = str(item.get("label") or item.get("name") or key).strip()
            aliases = item.get("aliases") or []
            out.append(
                {
                    "key": key,
                    "label": label,
                    "aliases": [str(a) for a in aliases if str(a).strip()],
                }
            )
        else:
            text = str(item or "").strip()
            if text:
                out.append({"key": text, "label": text, "aliases": []})
    return out or [dict(c) for c in DEFAULT_COLUMNS]


def lookups(columns: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {c["key"]: c for c in columns}


def _match_key(row_key: Any, candidates: List[str]) -> bool:
    text = str(row_key).strip()
    for cand in candidates:
        if not cand:
            continue
        if text == cand or text.lower() == cand.lower():
            return True
    return False


def pick_by_key(row: Dict[str, Any], key: str, columns: List[Dict[str, Any]]) -> str:
    """从字典行里按内部 key 取值（兼容中文表头 / 英文别名 / 标签）"""
    column = lookups(columns).get(key)
    candidates = [key]
    if column:
        candidates = [key, *column.get("aliases", []), str(column.get("label") or "")]
    for actual, value in row.items():
        if not _match_key(actual, candidates):
            continue
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def parse_number(text: Any) -> Optional[float]:
    """从任意文本里抽出第一个数字，例如 '$110.40 in fees' -> 110.40"""
    if text is None:
        return None
    match = _NUM_RE.search(str(text).replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group())
    except ValueError:
        return None


def parse_percent(text: Any) -> Optional[float]:
    """'1.28%' -> 1.28（百分数绝对值）"""
    return parse_number(text)


def outstanding_count(status_text: Any) -> int:
    """从 '6 Outstanding defects' 里解析未决缺陷数量"""
    match = _OUTSTANDING_RE.search(str(status_text or ""))
    if not match:
        return 0
    try:
        return int(match.group(1))
    except ValueError:
        return 0


def severity(
    value_text: Any,
    status_text: Any,
    *,
    warn: float = 0.5,
    high: float = 1.0,
) -> str:
    """判定严重度：high / warn / good / unknown"""
    status = str(status_text or "").lower()
    pct = parse_percent(value_text)
    level = "unknown" if pct is None else "good"
    if pct is not None:
        if pct >= high:
            level = "high"
        elif pct >= warn:
            level = "warn"
    if outstanding_count(status_text) > 0 and level in ("good", "unknown"):
        level = "warn"
    if any(word in status for word in _GOOD_WORDS) and (pct is None or pct <= 0):
        level = "good"
    return level


def normalize_rows(
    rows: Any,
    columns: Optional[List[Dict[str, Any]]] = None,
    *,
    warn: float = 0.5,
    high: float = 1.0,
) -> List[Dict[str, Any]]:
    """把二维列表 / 字典列表统一成标准条目列表"""
    cols = columns or normalize_columns(None)
    keys = [c["key"] for c in cols]
    items: List[Dict[str, Any]] = []
    for index, raw in enumerate(rows or []):
        if raw is None:
            continue
        if isinstance(raw, dict):
            values = {key: pick_by_key(raw, key, cols) for key in keys}
        elif isinstance(raw, (list, tuple)):
            values = {}
            for pos, key in enumerate(keys):
                value = raw[pos] if pos < len(raw) else ""
                values[key] = "" if value is None else str(value).strip()
        else:
            values = {keys[0]: str(raw).strip()}
        if not any(values.values()):
            continue
        values["index"] = index
        values["severity"] = severity(
            values.get("value", ""), values.get("status", ""), warn=warn, high=high
        )
        values["fee_amount"] = parse_number(values.get("fee"))
        values["percent"] = parse_percent(values.get("value"))
        values["outstanding"] = outstanding_count(values.get("status"))
        items.append(values)
    return items


def group_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按“店铺账号 + 运营”分组，保持首次出现顺序"""
    groups: List[Dict[str, Any]] = []
    index: Dict[tuple, Dict[str, Any]] = {}
    for item in items:
        key = (item.get("account", ""), item.get("operator", ""))
        bucket = index.get(key)
        if bucket is None:
            bucket = {
                "account": item.get("account", ""),
                "operator": item.get("operator", ""),
                "items": [],
            }
            index[key] = bucket
            groups.append(bucket)
        bucket["items"].append(item)
    return groups


def summarize(
    items: List[Dict[str, Any]], groups: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """汇总统计，用于消息头部与网页 KPI"""
    fee_total = 0.0
    outstanding_total = 0
    counts = {"high": 0, "warn": 0, "good": 0, "unknown": 0}
    for item in items:
        fee = item.get("fee_amount")
        if fee:
            fee_total += fee
        outstanding_total += int(item.get("outstanding") or 0)
        level = item.get("severity", "unknown")
        counts[level] = counts.get(level, 0) + 1
    return {
        "row_count": len(items),
        "account_count": len(groups),
        "operator_count": len({g["operator"] for g in groups if g.get("operator")}),
        "fee_total": round(fee_total, 2),
        "fee_total_text": "${:,.2f}".format(fee_total),
        "outstanding_total": outstanding_total,
        "severity": counts,
    }


def columns_brief(columns: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    return [{"key": c["key"], "label": c["label"]} for c in columns]
