"""复用现有路径时的「固定搭配门槛」校验。

口径（2026-12-19 用户定）：
- 本产品配件与该路径表内固定搭配**至少 5 项相同**才能归到同一类目；
- 本产品配件**不足 5 项时，两边集合必须完全一致**（本产品每件能对上，表内每件也要被覆盖）；
- 表内该路径固定搭配**只剩本体**（剔掉本体后一项不剩）= 这个类目明确无配件，本产品有配件
  就一项也对不上 → 同样报冲突；只有 `fixed_bundle` 根本没填（空串）才跳过；
- 比对用包含式模糊匹配（`卡片` / `大张卡片` 算同一件）；
- 配件名先按「类别后缀」归一（`茶壶挂坠` ≈ `南瓜挂坠` ≈ `挂坠`，2026-12-22）

从 `result_audit` 拆出（那个文件超 300 行），`result_audit` 仍再导出 `bundle_mismatch_conflict`。
"""

from __future__ import annotations

from typing import Any

from ..models import CategoryPath, CategorySource, ProductDraft
from ..utils.text_normalize import norm_key, normalize
from .accessory_kind import category_keys, suffixes_of
from .bundle_builder import product_accessories
from .bundle_split import split_bundle, split_bundle_optional
from .ruleset import apply_aliases

__all__ = ["bundle_extra_conflict", "bundle_mismatch_conflict"]

# 复用时固定搭配至少要这么多项对得上；本产品配件不足这个数就要求两边完全一致。
_MIN_BUNDLE_MATCH = 5


def _bundle_keys(items: Any, generic: set[str], body: set[str]) -> set[str]:
    """配件名归一化，剔除泛化词与本体名（表内固定搭配末项常就是本体）。"""
    out: set[str] = set()
    for item in items:
        key = norm_key(str(item))
        if key and key not in generic and key not in body:
            out.add(key)
    return out


def _same_item(left: str, right: str) -> bool:
    """两个配件名是不是同一件（全等，或一方包含另一方且长度 ≥ 2）。"""
    if left == right:
        return True
    if len(left) >= 2 and left in right:
        return True
    return len(right) >= 2 and right in left


def _alias_keys(keys: set[str], rules: Any) -> set[str]:
    """把配件 key 再过一次别名归一：挂饰 / 挂件 算同一件（同义配件写法视为同一项）。"""
    alias_map = getattr(rules, "alias_map", None) or {}
    if not alias_map:
        return keys
    return {apply_aliases(normalize(key), alias_map) for key in keys}


def _matched_count(mine: set[str], history: set[str]) -> int:
    """本产品配件里能与表内固定搭配对上的条目数。"""
    return sum(1 for left in mine if any(_same_item(left, right) for right in history))


def _unmatched(history: set[str], mine: set[str]) -> set[str]:
    """表内固定搭配里、本产品没有对上的项（不足 5 项时要求两边完全一致）。"""
    return {right for right in history if not any(_same_item(left, right) for left in mine)}


def bundle_extra_conflict(mine: set[str], history: set[str], path: CategoryPath) -> str:
    """本产品配件不足 5 项、但表内固定搭配还有它没有的项 → 两边不一致。"""
    extra = _unmatched(history, mine)
    if not extra:
        return ""
    return (
        f"复用的路径「{path.label()}」本产品配件只有 {'+'.join(sorted(mine)[:6])}（不足 "
        f"{_MIN_BUNDLE_MATCH} 项），但表内固定搭配还有 {'+'.join(sorted(extra)[:6])} 是本产品没有的；"
        f"不足 {_MIN_BUNDLE_MATCH} 项时两边必须完全一致；"
        "不得复用固定搭配不符的现有路径，请改选配件相符的路径，或按规则新建二三级"
    )


def bundle_mismatch_conflict(
    result: Any, draft: ProductDraft, *, rules: Any, index: Any
) -> str:
    """复用现有路径的固定搭配门槛（≥5 项相同 / 不足 5 项两边一致 / 无配件路径不得带配件）。

    Args:
        result: AI 判断结果（提供三级类目名与 `category_source`）。
        draft: 采购表草稿（提供配件清单）。
        rules: 规则视图（取泛化词表）。
        index: 类目知识库（查该路径表内固定搭配）。

    Returns:
        冲突说明；通过或无从判断时返回空串。
    """
    if rules is None or index is None or not result.level1:
        return ""
    if result.category_source is not CategorySource.REUSED:
        return ""
    path = CategoryPath(level1=result.level1, level2=result.level2, level3=result.level3)
    node = next((n for n in index.nodes if n.path == path), None)
    if node is None or not node.fixed_bundle:
        return ""
    generic = {norm_key(str(w)) for w in rules.classifier.get("generic_bundle_words", [])}
    body = {norm_key(n) for n in path.as_tuple() if norm_key(n)}
    history = _bundle_keys(
        (*split_bundle(node.fixed_bundle, rules), *split_bundle_optional(node.fixed_bundle, rules)),
        generic,
        body,
    )
    mine = _bundle_keys(
        product_accessories(draft, getattr(result, "image_facts_text", ""), rules), generic, body
    )
    history = _alias_keys(history, rules)
    mine = _alias_keys(mine, rules)
    suffixes = suffixes_of(rules)
    history = category_keys(history, suffixes)
    mine = category_keys(mine, suffixes)
    if not mine:
        return ""
    need = min(_MIN_BUNDLE_MATCH, len(mine))
    got = _matched_count(mine, history)
    if got >= need:
        if len(mine) >= _MIN_BUNDLE_MATCH:
            return ""
        return bundle_extra_conflict(mine, history, path)
    head = (
        f"表内固定搭配是 {'+'.join(sorted(history)[:6])}，"
        if history
        else "表内固定搭配只有本体（该路径无配件），"
    )
    return (
        f"复用的路径「{path.label()}」{head}"
        f"本产品配件（采购表 + 视觉可见配件，已剔无法确认）是 {'+'.join(sorted(mine)[:6])}，"
        f"能对上的只有 {got} 项（需 {need} 项："
        f"至少 {_MIN_BUNDLE_MATCH} 项相同，不足 {_MIN_BUNDLE_MATCH} 项时两边需完全一致）；"
        "不得复用固定搭配不符的现有路径，请改选配件相符的路径，或按规则新建二三级"
    )
