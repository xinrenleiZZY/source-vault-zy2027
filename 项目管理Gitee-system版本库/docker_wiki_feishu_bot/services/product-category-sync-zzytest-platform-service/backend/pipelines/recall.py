"""召回：给一个产品找出候选类目路径（零 LLM）。

层次（逐层放宽，L2 是 L1 的预处理、不单独打分）：
- **L1 名称直配**：品名逐级比对一级/二级/三级全名，以及 `core_word` / `qualifier` 分档
- **L1.5 字符近似**：类目名与品名的字符覆盖率（`SequenceMatcher` 匹配块 ÷ 类目名长），不靠词表
- **L2 别名归一**：先把 `挂件`→`挂饰` 之类别名换成标准词形，再走 L1
- **L3 配件集相似**：采购表配件集与历史「固定搭配」（**含括号内可选配件**）做 Jaccard
- **L4 图片事实命中**：图片事实文本对类目名的字符覆盖（与 L1.5 同口径，非 `contains`）
- **L5 核心词兜底**：前五层全空时才用

本模块只产出候选与得分，**不做最终裁决**（选哪个由 LLM 在候选内定）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from ..models import Candidate, CategoryIndex, CategoryNode
from ..utils.text_normalize import normalize
from .bundle_split import split_bundle
from .level1_anchor import anchor_candidates
from .recall_layers import (
    bundle_layer,
    char_layer,
    core_fallback,
    core_map,
    image_layer,
    name_layer,
)
from .ruleset import Ruleset, apply_aliases

__all__ = [
    "RecallResult",
    "Ruleset",
    "load_rules",
    "recall",
    "split_bundle",
    "split_bundle_optional",
]

from .bundle_split import split_bundle_optional  # noqa: E402  (再导出，供调用方统一入口)
from .ruleset import load_rules  # noqa: E402  (再导出，供调用方统一入口)


@dataclass(frozen=True)
class RecallResult:
    """召回结果。

    Attributes:
        candidates: 候选列表（已排序、已截断）。
        recall_empty: 是否五层一条都没命中。
        level1_names: 命中的一级类目名（去重保序）。
    """

    candidates: tuple[Candidate, ...]
    recall_empty: bool
    level1_names: tuple[str, ...]


@dataclass(frozen=True)
class _Probe:
    """一次召回的上下文（避免在函数间传 8 个参数）。

    Attributes:
        product: 已归一化 + 已过别名的品名。
        components: 采购表配件名。
        facts: 已归一化的图片事实文本。
        haystack: 正文与事实拼成的兑底文本。
        core_of: 类目 → (core, qualifier)。
        core_counts: core → 成员数。
        rules: 规则视图。
    """

    product: str
    components: tuple[str, ...]
    facts: str
    haystack: str
    core_of: Mapping[str, tuple[str, str]]
    core_counts: Mapping[str, int]
    rules: Ruleset


def _score_node(node: CategoryNode, probe: _Probe) -> tuple[float, int, str, int, str] | None:
    """按 L1→L1.5→L3→L4→L5 的优先级给单个节点打分。

    Args:
        node: 待评分类目。
        probe: 召回上下文。

    Returns:
        `(score, matched_len, level1, row_no, reason)`；未命中返回 None。
    """
    scores = probe.rules.scores
    thresholds = probe.rules.thresholds
    hit = name_layer(node, probe.product, probe.core_of, probe.core_counts, scores)
    if hit is None:
        hit = char_layer(node, probe.product, scores, thresholds)
    if hit is None:
        bundled = bundle_layer(node, probe.components, probe.rules)
        hit = (bundled[0], bundled[1], 0) if bundled else None
    if hit is None:
        imaged = image_layer(node, probe.facts, probe.core_of, scores, thresholds)
        hit = (imaged[0], imaged[1], 0) if imaged else None
    if hit is None:
        fallback = core_fallback(node, probe.haystack, probe.core_of, scores)
        hit = (fallback[0], fallback[1], 0) if fallback else None
    if hit is None:
        return None
    return hit[0], hit[2], node.path.level1, node.row_no, hit[1]


def _score_all(index: CategoryIndex, probe: _Probe) -> list[tuple[float, int, str, int, str]]:
    """给索引里全部节点打分。

    Args:
        index: 类目知识库。
        probe: 召回上下文。

    Returns:
        命中的打分元组列表（未排序）。
    """
    scored: list[tuple[float, int, str, int, str]] = []
    for node in index.nodes:
        item = _score_node(node, probe)
        if item is not None:
            scored.append(item)
    return scored


def _to_candidates(
    kept: Sequence[tuple[float, int, str, int, str]],
    index: CategoryIndex,
) -> tuple[Candidate, ...]:
    """把打分元组还原成 `Candidate`。

    Args:
        kept: `_limit` 截断后的元组。
        index: 类目知识库（按行号取回路径）。

    Returns:
        候选元组。
    """
    by_row = {node.row_no: node for node in index.nodes}
    return tuple(
        Candidate(
            path=by_row[row].path,
            score=score,
            hit_reason=reason,
            source_row=row,
            fixed_bundle=by_row[row].fixed_bundle,
        )
        for score, _matched, _level1, row, reason in kept
        if row in by_row
    )


def _limit(
    scored: Sequence[tuple[float, int, str, int, str]],
    index: CategoryIndex,
    max_level1: int,
    max_paths: int,
) -> tuple[tuple[float, int, str, int, str], ...]:
    """按「一级类目数」和「完整路径数」双上限截断。

    排序：`score desc → 匹配名长度 desc → 频次 desc → 行号 asc`。

    Args:
        scored: `(score, matched_len, level1, row_no, reason)`。
        index: 类目索引（用于统计频次）。
        max_level1: 一级类目上限。
        max_paths: 完整路径上限。

    Returns:
        截断后的列表。
    """
    freq: dict[str, int] = {}
    for node in index.nodes:
        freq[node.path.level1] = freq.get(node.path.level1, 0) + 1
    ordered = sorted(scored, key=lambda item: (-item[0], -item[1], -freq.get(item[2], 0), item[3]))
    kept_l1: list[str] = []
    for _score, _matched, level1, _row, _reason in ordered:
        if level1 in kept_l1:
            continue
        if len(kept_l1) >= max_level1:
            continue
        kept_l1.append(level1)
    allowed = set(kept_l1)
    return tuple(item for item in ordered if item[2] in allowed)[:max_paths]


# 结构性兜底（改动 29）：图片明明拍出「悬挂 / 挂绳」而候选里一条挂饰族都没有时，
# 补几条挂饰类目进去 —— 否则视觉写成「圆形卡片」还是「圆形挂饰」就决定了候选池。
_HANG_WORDS = ("悬挂", "挂绳", "吊绳", "挂链", "吊线")
_HANGER_KEY = "挂饰"
_STRUCTURE_SCORE = 0.5
_MAX_STRUCTURE_EXTRA = 4


def _structure_fallback(
    candidates: Sequence[Candidate], index: CategoryIndex, facts: str
) -> tuple[Candidate, ...]:
    """按「悬挂结构」补挂饰族候选（已有则不补）。

    Args:
        candidates: 正常召回得到的候选。
        index: 类目知识库。
        facts: 已归一化的图片事实文本。

    Returns:
        追加的候选（最多 `_MAX_STRUCTURE_EXTRA` 条）；不适用时返回空元组。
    """
    if not facts or not any(word in facts for word in _HANG_WORDS):
        return ()
    if any(_HANGER_KEY in item.path.level1 for item in candidates):
        return ()
    seen = {(item.path.level1, item.path.level2, item.path.level3) for item in candidates}
    extra: list[Candidate] = []
    for node in index.nodes:
        if _HANGER_KEY not in node.path.level1:
            continue
        key = (node.path.level1, node.path.level2, node.path.level3)
        if key in seen:
            continue
        seen.add(key)
        extra.append(
            Candidate(
                path=node.path,
                score=_STRUCTURE_SCORE,
                hit_reason="结构兜底（悬挂/挂绳）",
                source_row=node.row_no,
                fixed_bundle=node.fixed_bundle,
            )
        )
        if len(extra) >= _MAX_STRUCTURE_EXTRA:
            break
    return tuple(extra)


def recall(
    *,
    product_name: str,
    index: CategoryIndex,
    rules: Ruleset,
    components: Sequence[str] = (),
    content_text: str = "",
    image_facts: str = "",
    max_level1: int | None = None,
    max_paths: int | None = None,
) -> RecallResult:
    """对一个产品做五层召回。

    Args:
        product_name: 原始产品品名（未归一化）。
        index: 类目知识库。
        rules: 规则视图。
        components: 采购表抽出的配件名。
        content_text: 采购表「产品内容」文本。
        image_facts: 视觉节点产出的图片事实文本。
        max_level1: 一级类目上限，默认取 `thresholds.max_level1`。
        max_paths: 路径上限，默认取 `thresholds.max_paths`。

    Returns:
        召回结果；`recall_empty=True` 表示进入「新拟模式」。
    """
    product = apply_aliases(normalize(product_name), rules.alias_map)
    core_of, core_counts = core_map(rules, index.level1_names)
    probe = _Probe(
        product=product,
        components=tuple(components),
        facts=normalize(image_facts),
        haystack=normalize(f"{content_text} {image_facts}"),
        core_of=core_of,
        core_counts=core_counts,
        rules=rules,
    )
    limit_l1 = int(max_level1 or rules.thresholds.get("max_level1", 8))
    limit_paths = int(max_paths or rules.thresholds.get("max_paths", 6))
    kept = _limit(_score_all(index, probe), index, limit_l1, limit_paths)
    candidates = _to_candidates(kept, index)
    candidates = candidates + anchor_candidates(
        product_name, index, probe.core_of, candidates
    )
    candidates = candidates + _structure_fallback(candidates, index, probe.facts)
    level1_names: list[str] = []
    for item in candidates:
        if item.path.level1 not in level1_names:
            level1_names.append(item.path.level1)
    return RecallResult(
        candidates=candidates,
        recall_empty=not candidates,
        level1_names=tuple(level1_names),
    )
