"""@ 名单匹配：把请求里的「运营」值解析成名单里的用户 ID。

名单（`app/feishu_name_open_id.json`）的键是人工维护的「班次-姓名」，例如
`运营A班-李柳娟`；而上游数据可能写成 `运营-李柳娟`、`运营B班-李柳娟`、
`运营助理B班-李柳娟` 等。人员调岗、改昵称都会让整串文本对不上，因此：

1. 先按规范化后的完整键精确匹配（忽略空格、全角/半角连字符、大小写）；
2. 精确匹配失败时，退化为「人名」匹配（最后一个连字符之后的部分），
   仅当该人名在名单里唯一对应同一个用户 ID 时才采用；
3. 都不命中视为未匹配，由调用方显式告警——绝不静默跳过（CR-5.3）。
"""

from __future__ import annotations

import unicodedata
from typing import Dict, Iterable, List, Optional, Tuple

EXACT = "exact"
BY_NAME = "name"
NONE = "none"

_SEPARATORS = ("－", "—", "–", "_", "/", "／")
_SPACES = (" ", "\u3000", "\t", "\xa0")


def normalize_name(text: object) -> str:
    """全角转半角、去空格、统一连字符、统一小写，用于比对。"""
    value = unicodedata.normalize("NFKC", str(text or ""))
    for space in _SPACES:
        value = value.replace(space, "")
    for separator in _SEPARATORS:
        value = value.replace(separator, "-")
    return value.strip().lower()


def personal_name(text: object) -> str:
    """取「班次-姓名」里的姓名部分（最后一个连字符之后）。"""
    normalized = normalize_name(text)
    return normalized.rsplit("-", 1)[-1] if normalized else ""


def match_user(operator: object, at_map: Dict[str, str]) -> Tuple[Optional[str], str]:
    """返回 (用户 ID, 匹配方式)；匹配方式为 exact / name / none。"""
    key = normalize_name(operator)
    if not key or not at_map:
        return None, NONE

    for name, user_id in at_map.items():
        if normalize_name(name) == key:
            return user_id, EXACT

    target = personal_name(operator)
    if not target:
        return None, NONE

    # 同一人可能配了多个别名（都指向同一个 ID），按 ID 去重后再判断歧义
    hits = {at_map[name] for name in at_map if personal_name(name) == target}
    if len(hits) == 1:
        return next(iter(hits)), BY_NAME
    return None, NONE


def resolve_mentions(
    operators: Iterable[object], at_map: Dict[str, str]
) -> Tuple[Dict[str, str], List[str], List[str]]:
    """批量解析，返回 (运营文本 -> 用户 ID, 未匹配列表, 按人名兜底命中的列表)。"""
    resolved: Dict[str, str] = {}
    unmatched: List[str] = []
    by_name: List[str] = []
    seen: set[str] = set()

    for operator in operators:
        text = str(operator or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        user_id, how = match_user(text, at_map)
        if not user_id:
            unmatched.append(text)
            continue
        resolved[text] = user_id
        if how == BY_NAME:
            by_name.append(text)

    return resolved, unmatched, by_name


__all__ = [
    "BY_NAME",
    "EXACT",
    "NONE",
    "match_user",
    "normalize_name",
    "personal_name",
    "resolve_mentions",
]
