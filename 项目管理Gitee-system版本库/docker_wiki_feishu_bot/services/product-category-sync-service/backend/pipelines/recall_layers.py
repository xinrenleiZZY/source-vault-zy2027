"""召回的五层打分函数（纯函数，无状态）。

从 `recall.py` 拆出，只为让单文件不超 300 行；调用方仍走 `recall.recall()`。
每个 `*_layer` 返回 `(得分, 命中原因[, 匹配名长度])`，未命中返回 None。
"""

from __future__ import annotations

from typing import Mapping, Sequence

from ..models import CategoryNode
from ..utils.text_normalize import norm_key, normalize
from .accessory_kind import category_keys, suffixes_of
from .bundle_split import split_bundle, split_bundle_optional
from .char_match import char_hit
from .core_family import core_map
from .ruleset import Ruleset

__all__ = [
    "bundle_layer",
    "char_layer",
    "core_fallback",
    "core_map",
    "image_layer",
    "name_layer",
]

_REASON_EXACT = "全等"
_REASON_LEVEL = {"level1": "品名含一级名", "level2": "品名含二级名", "level3": "品名含三级名"}
_REASON_CHAR = "类目名近似"
_REASON_CORE_QUAL = "含核心词+区分词"
_REASON_CORE_SINGLE = "含核心词（族内唯一）"
_REASON_CORE_MULTI = "含核心词（族内多成员）"
_REASON_BUNDLE = "配件集相似"
_REASON_IMAGE = "图片事实命中"
_REASON_CORE_FALLBACK = "核心词兜底"


def name_layer(
    node: CategoryNode,
    product: str,
    core_of: Mapping[str, tuple[str, str]],
    core_counts: Mapping[str, int],
    scores: Mapping[str, float],
) -> tuple[float, str, int] | None:
    """L1：逐级全名 + core/qualifier 分档。

    Args:
        node: 一个类目路径。
        product: 已归一化并做过别名替换的品名。
        core_of: 类目 → (core, qualifier)。
        core_counts: core → 成员数。
        scores: 得分常量。

    Returns:
        `(得分, 命中原因, 匹配名长度)`；未命中返回 None。
        第三个值是 tie-break：同分时**匹配到的名字越长越具体**（`手环120pcs` 胜过 `手环`）。
    """
    levels = (
        ("level1", node.path.level1),
        ("level2", node.path.level2),
        ("level3", node.path.level3),
    )
    best: tuple[float, str, int] | None = None
    for level_key, raw_name in levels:
        name = normalize(raw_name or "")
        if not name:
            continue
        if product == name:
            return scores["exact"], _REASON_EXACT, len(name)
        if name in product:
            score = float(scores[f"full_name_{level_key}"])
            if best is None or score > best[0]:
                best = (score, _REASON_LEVEL[level_key], len(name))

    key = normalize(node.path.level1)
    core, qualifier = core_of.get(key, (key, ""))
    if not core or core not in product:
        return best
    if qualifier and qualifier in product:
        cand = (float(scores["core_plus_qualifier"]), _REASON_CORE_QUAL, len(core) + len(qualifier))
    elif core_counts.get(core, 1) <= 1:
        cand = (float(scores["core_only_single_member"]), _REASON_CORE_SINGLE, len(core))
    else:
        cand = (float(scores["core_only_multi_member"]), _REASON_CORE_MULTI, len(core))
    if best is None or cand[0] > best[0]:
        best = cand
    return best


def _clean_items(items: Sequence[str], generic: set[str]) -> set[str]:
    """把配件名归一化并剔除泛化词（**整项相等**，不做子串替换）。

    Args:
        items: 配件名序列。
        generic: 已归一化的泛化词集合。

    Returns:
        归一化后的配件集合。
    """
    out: set[str] = set()
    for item in items:
        key = norm_key(item)
        if key and key not in generic:
            out.add(key)
    return out


def char_layer(
    node: CategoryNode,
    product: str,
    scores: Mapping[str, float],
    thresholds: Mapping[str, float],
) -> tuple[float, str, int] | None:
    """L1.5：类目名与品名的字符覆盖率（不依赖词表）。

    解决「类目名必须一字不差出现在品名里」的死穴：`灯盒子` 对 `灯纸盒子`、
    `磁贴` 对 `冰箱贴`、`DIY手工套装` 对 `DIY套装`。

    Args:
        node: 一个类目路径。
        product: 已归一化并做过别名替换的品名。
        scores: 得分常量（`l1_char_base` / `l1_char_weight`）。
        thresholds: 门槛（`char_floor` / `char_min_chars`）。

    Returns:
        `(得分, 命中原因, 匹配字数)`；未命中返回 None。
    """
    floor = float(thresholds.get("char_floor", 0.5))
    min_chars = int(thresholds.get("char_min_chars", 2))
    base = float(scores.get("l1_char_base", 0.55))
    weight = float(scores.get("l1_char_weight", 0.35))
    best: tuple[float, str, int] | None = None
    for part in (node.path.level1, node.path.level2, node.path.level3):
        hit = char_hit(part or "", product, floor=floor, min_chars=min_chars)
        if hit is None:
            continue
        candidate = (base + hit[0] * weight, _REASON_CHAR, hit[1])
        if best is None or candidate[0] > best[0] or (
            candidate[0] == best[0] and candidate[2] > best[2]
        ):
            best = candidate
    return best


def bundle_layer(
    node: CategoryNode,
    components: Sequence[str],
    rules: Ruleset,
) -> tuple[float, str] | None:
    """L3：配件集与历史「固定搭配」的 Jaccard 相似。

    历史固定搭配的**括号内可选配件也算真配件**（例：`灯笼+（纸球/螺旋挂/扇花）`
    的可选组是这套产品的实际构成），所以两边取并集后再比。

    Args:
        node: 候选路径。
        components: 本产品从采购表抽出的配件名。
        rules: 规则视图。

    Returns:
        `(得分, 原因)`；未命中返回 None。
    """
    if not components or not node.fixed_bundle:
        return None
    generic = {norm_key(str(w)) for w in rules.classifier.get("generic_bundle_words", [])}
    mine = _clean_items(components, generic)
    history_items = set(split_bundle(node.fixed_bundle, rules)) | set(
        split_bundle_optional(node.fixed_bundle, rules)
    )
    history = _clean_items(tuple(history_items), generic)
    if not mine or not history:
        return None
    suffixes = suffixes_of(rules)
    mine = category_keys(mine, suffixes)
    history = category_keys(history, suffixes)
    inter = mine & history
    jaccard = len(inter) / len(mine | history)
    min_hits = int(rules.thresholds.get("min_bundle_hits", 2))
    min_jaccard = float(rules.thresholds.get("min_bundle_jaccard", 0.5))
    if jaccard < min_jaccard and len(inter) < min_hits:
        return None
    score = float(rules.scores["l3_base"]) + jaccard * float(rules.scores["l3_jaccard_weight"])
    return score, _REASON_BUNDLE


def image_layer(
    node: CategoryNode,
    image_facts: str,
    core_of: Mapping[str, tuple[str, str]],
    scores: Mapping[str, float],
    thresholds: Mapping[str, float],
) -> tuple[float, str] | None:
    """L4：图片事实命中类目名或核心词（覆盖率判定，不用 contains）。

    ⚠️ 用 `contains` 时只要视觉节点换个说法就全废：事实里写「悬挂式墙饰」
    而类目叫「挂饰」→ 差一个字就不命中（实测某条真实产品召回为 0）。

    Args:
        node: 候选路径。
        image_facts: 视觉节点产出的纯文本事实（已归一化）。
        core_of: 类目 → (core, qualifier)。
        scores: 得分常量。
        thresholds: 门槛（`char_floor` / `char_min_chars`）。

    Returns:
        `(得分, 原因)`；未命中返回 None。
    """
    if not image_facts:
        return None
    floor = float(thresholds.get("char_floor", 0.5))
    min_chars = int(thresholds.get("char_min_chars", 2))
    key = normalize(node.path.level1)
    names = [n for n in (node.path.level1, node.path.level2, node.path.level3) if n]
    names.append(core_of.get(key, (key, ""))[0])
    best = 0.0
    for name in names:
        hit = char_hit(name, image_facts, floor=floor, min_chars=min_chars)
        if hit is not None and hit[0] > best:
            best = hit[0]
    if best <= 0:
        return None
    return float(scores["l4_image_fact"]) * (0.6 + 0.4 * best), _REASON_IMAGE


def core_fallback(
    node: CategoryNode,
    haystack: str,
    core_of: Mapping[str, tuple[str, str]],
    scores: Mapping[str, float],
) -> tuple[float, str] | None:
    """L5：核心词在产品内容或图片事实里出现。

    Args:
        node: 候选路径。
        haystack: 已归一化的「产品内容 + 图片事实」拼接文本。
        core_of: 类目 → (core, qualifier)。
        scores: 得分常量。

    Returns:
        `(得分, 原因)`；未命中返回 None。
    """
    if not haystack:
        return None
    key = normalize(node.path.level1)
    core = core_of.get(key, (key, ""))[0]
    if core and core in haystack:
        return float(scores["l5_core_fallback"]), _REASON_CORE_FALLBACK
    return None
