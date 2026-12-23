"""把采购表草稿 + AI 结论包装成分类计划。

这里定义 AI 判断的注入契约（`AnalyzerPort` / `AnalysisResult`），并负责
「草稿 → 召回 → 分析 → 计划」这一段。**不连任何外部服务**，也不碰写回。

`analyzer` 为 None 或返回 None 时不编造结论，一律落到 `UnprocessedItem` ——
宁可在页面上缺一行，也不要写进一条来源不明的类目。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence

from ..models import (
    BundleItem,
    CategoryIndex,
    CategoryPath,
    CategorySource,
    ClassificationPlan,
    Decision,
    ProductDraft,
    UnprocessedItem,
)
from ..utils.text_normalize import norm_key
from .bundle_builder import verify_bundle, visible_scope
from .naming import check_naming
from .plan_assemble import bundle_for, evidence_text, naming_gate
from .plan_checks import (
    existing_row,
    level1_has_children,
    missing_mutex_evidence,
    set_size_mismatch,
)
from .recall import RecallResult, recall
from .recall_layers import core_map
from .ruleset import Ruleset
from .synonym_pending import near_warnings
from .taxonomy_index import TaxonomySnapshot

__all__ = ["AnalysisResult", "AnalyzerPort", "build_plans", "model_plan"]

# 会真的写表的结论（重复类目 / 待复核，2026-12-19 起也写）。
_WRITABLE = (Decision.REUSED, Decision.PROPOSE_LOWER_LEVEL, Decision.DUPLICATE, Decision.NEEDS_REVIEW)


@dataclass(frozen=True)
class AnalysisResult:
    """AI 判断节点的产出（与 Dify 契约 §5.2 的键一一对应）。

    Attributes:
        status: `ok` / `need_review`。
        level1: 一级类目；`need_review` 时可为 None。
        level2: 二级类目。
        level3: 三级类目。
        bundle_items: 固定搭配候选（还会被 `verify_bundle` 按 R8 复核）。
        category_source: 类目是复用还是新拟。
        reason: 一句话依据。
        image_facts_text: 视觉节点输出的原始事实。
        reference_product_name: 参考产品品名（仅作追溯标签，可空）。
    """

    status: str = "ok"
    level1: str | None = None
    level2: str | None = None
    level3: str | None = None
    bundle_items: tuple[BundleItem, ...] = ()
    category_source: CategorySource = CategorySource.REUSED
    reason: str = ""
    image_facts_text: str = ""
    reference_product_name: str | None = None


class AnalyzerPort(Protocol):
    """AI 入口（Dify 视觉 + 本地判定的两阶段契约）。

    拆两阶段是为了让召回能用上图片事实（L4/L5），否则候选在视觉之前就定死了。
    """

    def facts(self, draft: ProductDraft) -> str | None:
        """第一阶段：返回图片事实；None 表示视觉失败/无图。"""

    def decide(
        self,
        draft: ProductDraft,
        candidates: Sequence[Any],
        *,
        recall_empty: bool,
        existing_level1: Sequence[str],
        facts: str,
    ) -> AnalysisResult | None:
        """第二阶段：给结论；None 表示需人工或调用失败。"""


def model_plan(
    draft: ProductDraft,
    rows: tuple[int, ...],
    result: AnalysisResult,
    *,
    found: RecallResult,
    rules: Ruleset,
    index: CategoryIndex | None = None,
) -> ClassificationPlan:
    """把一份 AI 结果包装成分类计划（含 R8 复核与命名校验）。

    命名不合规（R1–R5）不直接改字，而是降级为 `NEEDS_REVIEW` ——
    自动改名会让人找不到自己在表里写过的词。

    Args:
        draft: 采购表草稿。
        rows: 该产品对应的新表行号。
        result: AI 判断结果。
        found: 召回结果（提供候选与是否空召回）。
        rules: 规则视图。
        index: 类目知识库（用于「类目已在表里」与「该一级下已有二级」两项判定）；
            None 时跳过这两项（供不依赖知识库的单测使用）。

    Returns:
        分类计划。
    """
    path: CategoryPath | None = None
    if result.level1:
        path = CategoryPath(
            level1=result.level1, level2=result.level2, level3=result.level3
        )
    proposed = result.category_source is CategorySource.PROPOSED
    bad, warnings = naming_gate(path, rules, proposed=proposed)
    decision = Decision.PROPOSE_LOWER_LEVEL if proposed else Decision.REUSED
    duplicate_of_row: int | None = None
    note = ""
    if result.status != "ok" or path is None or bad:
        decision = Decision.NEEDS_REVIEW
    elif path.level2 and set_size_mismatch(path.level2, draft.product_name):
        decision = Decision.NEEDS_REVIEW
        note = f"（本地复核：二级「{path.level2}」件数与产品名不一致）"
    elif decision is Decision.REUSED and index is not None:
        term = missing_mutex_evidence(path, index, evidence_text(draft, result))
        if term is not None:
            decision = Decision.NEEDS_REVIEW
            note = f"（本地复核：「{term}」在五处输入里都找不到证据）"
        else:
            duplicate_of_row = existing_row(path, index)
            if duplicate_of_row is not None:
                decision = Decision.DUPLICATE
            elif path.level2 is None and level1_has_children(path.level1, index):
                decision = Decision.NEEDS_REVIEW
                note = "（本地复核：只给了二级为空的一级）"
    writable = path is not None and decision in _WRITABLE
    return ClassificationPlan(
        draft=draft,
        decision=decision,
        category=path,
        category_source=result.category_source,
        bundle_items=bundle_for(draft, result, rules),
        claimed_bundle=tuple(item.name for item in result.bundle_items),
        candidates=found.candidates,
        recall_empty=found.recall_empty,
        reference_product_name=result.reference_product_name or None,
        reason=f"{result.reason}{note}",
        warnings=(*warnings, *near_warnings(result, index)),
        image_facts_text=result.image_facts_text,
        group_rows=rows if writable else (),
        matched_rows=rows,
        duplicate_of_row=duplicate_of_row,
    )


def _plan_group(
    group: Any,
    draft: ProductDraft | None,
    snapshot: TaxonomySnapshot,
    *,
    rules: Ruleset,
    analyzer: AnalyzerPort | None,
) -> ClassificationPlan | UnprocessedItem:
    """处理一个待分类组：没草稿记 `mapping`，否则走召回 + 分析。

    Args:
        group: `PendingGroup`。
        draft: 该组对应的草稿；None 表示没匹配到文件。
        snapshot: 类目快照。
        rules: 规则视图。
        analyzer: AI 判断入口。

    Returns:
        计划或未处理项（按类型区分，不靠哨兵值）。
    """
    if draft is None:
        return UnprocessedItem(
            product_name=group.product_name,
            stage="mapping",
            reason="没有找到对应的采购对接表",
        )
    return _analyze_and_plan(
        draft, group.rows, snapshot, rules=rules, analyzer=analyzer
    )


def _analyze_and_plan(
    draft: ProductDraft,
    rows: tuple[int, ...],
    snapshot: TaxonomySnapshot,
    *,
    rules: Ruleset,
    analyzer: AnalyzerPort | None,
) -> ClassificationPlan | UnprocessedItem:
    """召回 + 分析 + 包装成计划。

    Args:
        draft: 采购表草稿。
        rows: 该产品对应的新表行号。
        snapshot: 类目快照。
        rules: 规则视图。
        analyzer: AI 判断入口。

    Returns:
        计划或未处理项。
    """
    if analyzer is None:
        return UnprocessedItem(
            product_name=draft.product_name,
            source_file=draft.source_file,
            stage="judge",
            reason="未配置判定模型（DIFY_* 或 DEEPSEEK_* 缺配置）",
        )
    facts = analyzer.facts(draft)
    if facts is None:
        return UnprocessedItem(
            product_name=draft.product_name,
            source_file=draft.source_file,
            stage="vision",
            reason="视觉节点没有产出图片事实",
        )
    # 先拿事实再召回：这样 L4（图片事实命中）才真正生效
    found = recall(
        product_name=draft.product_name,
        index=snapshot.index,
        rules=rules,
        components=draft.components,
        content_text=" ".join(draft.content_lines),
        image_facts=facts,
    )
    result = analyzer.decide(
        draft,
        found.candidates,
        recall_empty=found.recall_empty,
        existing_level1=snapshot.index.level1_names,
        facts=facts,
    )
    if result is None:
        return UnprocessedItem(
            product_name=draft.product_name,
            source_file=draft.source_file,
            stage="judge",
            reason="判定模型未返回可用结论",
        )
    return model_plan(draft, rows, result, found=found, rules=rules, index=snapshot.index)


def build_plans(
    snapshot: TaxonomySnapshot,
    drafts: Mapping[str, ProductDraft],
    *,
    rules: Ruleset,
    analyzer: AnalyzerPort | None,
    logger: Any = None,
) -> tuple[tuple[ClassificationPlan, ...], list[UnprocessedItem]]:
    """对每个待处理产品行跑召回 + 分析，产出计划与未处理清单。

    Args:
        snapshot: 类目快照（含 `pending_groups` 与索引）。
        drafts: 产品名 → 已解析的采购表草稿。
        rules: 规则视图。
        analyzer: AI 判断入口；None 时全部记未处理。
        logger: 可选日志器。

    Returns:
        `(plans, unprocessed)`。
    """
    plans: list[ClassificationPlan] = []
    unprocessed: list[UnprocessedItem] = []
    for group in snapshot.pending_groups:
        outcome = _plan_group(
            group,
            drafts.get(group.product_name),
            snapshot,
            rules=rules,
            analyzer=analyzer,
        )
        if not isinstance(outcome, ClassificationPlan):
            unprocessed.append(outcome)
            continue
        plans.append(outcome)
        if logger is not None:
            label = outcome.category.level1 if outcome.category else "（无）"
            logger.debug(f"已判定 {outcome.draft.product_name} → {label}")
    return tuple(plans), unprocessed
