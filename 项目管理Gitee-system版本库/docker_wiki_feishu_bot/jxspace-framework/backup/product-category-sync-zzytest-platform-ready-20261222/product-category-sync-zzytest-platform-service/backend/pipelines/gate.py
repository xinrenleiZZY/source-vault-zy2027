"""闸门校验（方案 §9）：写回飞书前必须全过。

分工：
- **本模块**判「结论本身对不对」：类目是否真的命中现有集合、二三级命名是否合规、
  配件来源声明是否与采购表/图片事实一致、批次数量是否守恒。
- **写回层**判「写入动作对不对」：白名单 C/D/E/G、只写空一级的行、幂等。
  那三条依赖表结构与回读结果，不在这里做。

闸门不过只产生 `GateIssue`，**不改结论、不自动修**：
自动改名在历史数据上已明确禁止（见方案 §4.2），AI 生成的错名也不该由程序猜着修。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from ..models import (
    BundleSource,
    CategoryIndex,
    CategorySource,
    ClassificationPlan,
    Decision,
    RunReport,
)
from ..utils.text_normalize import normalize
from .bundle_builder import visible_scope
from .naming import check_naming
from .recall_layers import core_map
from .ruleset import Ruleset

__all__ = ["GateIssue", "check_batch", "check_plan", "path_keys"]

# 这些决策的产物会写进表，必须能落到一个真实类目路径上。
_WRITABLE_DECISIONS = (Decision.REUSED, Decision.PROPOSE_LOWER_LEVEL)


@dataclass(frozen=True)
class GateIssue:
    """一条闸门问题。

    Attributes:
        code: 问题码（`GATE_*`）。
        message: 可直接给人看的一句话。
        row_no: 涉及的新表行号；批次级问题为 None。
        product_name: 涉及的产品名。
    """

    code: str
    message: str
    row_no: int | None = None
    product_name: str = ""


def path_keys(index: CategoryIndex) -> set[tuple[str, str, str]]:
    """把知识库里的类目路径归一成三元组集合（用于判断「是否命中现有类目」）。

    Args:
        index: 类目知识库。

    Returns:
        `(一级, 二级, 三级)` 归一化元组集合；空层级用空串。
    """
    return {
        (
            normalize(node.path.level1),
            normalize(node.path.level2 or ""),
            normalize(node.path.level3 or ""),
        )
        for node in index.nodes
    }


def _path_key(plan: ClassificationPlan) -> tuple[str, str, str] | None:
    """把某个计划的结论路径转成同样的三元组。"""
    if plan.category is None:
        return None
    return (
        normalize(plan.category.level1),
        normalize(plan.category.level2 or ""),
        normalize(plan.category.level3 or ""),
    )


def _path_exists(key: tuple[str, str, str], paths: set[tuple[str, str, str]]) -> bool:
    """判断结论路径在现有类目里是否存在（按已填层级做前缀匹配）。

    二级/三级允许留空（R6）：只填一级时，只要表里有这个一级就算存在。
    否则表里该一级的行全都带二级时，会把合法的「只到一级」误判成幻觉路径。

    Args:
        key: 结论路径三元组（空层级为空串）。
        paths: 现有类目路径集合。

    Returns:
        存在为 True。
    """
    depth = len([part for part in key if part])
    if depth == 0:
        return False
    prefix = key[:depth]
    return any(path[:depth] == prefix for path in paths)


def _purchase_text(plan: ClassificationPlan) -> str:
    """采购表里能当配件来源的文本（F 列条目 + 子配件行的配件名）。"""
    return " ".join((*plan.draft.content_lines, *plan.draft.components))


def _bundle_issues(plan: ClassificationPlan) -> list[GateIssue]:
    """校验配件来源声明与本地文本是否一致（R8 的第二次独立确认）。

    Args:
        plan: 分类计划。

    Returns:
        问题列表。
    """
    issues: list[GateIssue] = []
    purchase = normalize(_purchase_text(plan))
    facts = visible_scope(plan.image_facts_text or "")
    for item in plan.bundle_items:
        if item.source is BundleSource.PRODUCT_BODY:
            continue
        key = normalize(item.name)
        if not key:
            continue
        if item.source is BundleSource.PURCHASE_SHEET:
            # 只查「仅采购表」项；BOTH 时采购表侧是模糊匹配，图上已能看到，不逐字校对（2026-12-21）。
            if key not in purchase:
                issues.append(
                    GateIssue(
                        "GATE_BUNDLE_PURCHASE_MISSING",
                        f"配件「{item.name}」标记为采购表来源，但采购表条目里找不到",
                        product_name=plan.draft.product_name,
                    )
                )
        if item.source in (BundleSource.IMAGE_FACT, BundleSource.BOTH):
            if key not in normalize(facts):
                issues.append(
                    GateIssue(
                        "GATE_BUNDLE_IMAGE_MISSING",
                        f"配件「{item.name}」标记为图片来源，但图片事实里找不到",
                        product_name=plan.draft.product_name,
                    )
                )
    return issues


def _naming_issues(
    plan: ClassificationPlan,
    core_of: dict[str, tuple[str, str]],
    rules: Ruleset,
) -> list[GateIssue]:
    """校验结论路径上二三级命名（R4/R5/R6/R7）。

    2026-12-19 口径：**只拦新建类目**（`category_source=proposed`）；
    复用的现有类目（老类目）不再产生阻断性闸门问题，只在 `plan.warnings` 里提示。

    Args:
        plan: 分类计划。
        core_of: 类目 → (core, qualifier)。
        rules: 规则视图。

    Returns:
        问题列表。
    """
    if plan.category is None or plan.category_source is not CategorySource.PROPOSED:
        return []
    if plan.decision is Decision.NEEDS_REVIEW:
        # 2026-12-19：待复核的结论也要写表（已在群提醒里标「待复核」），不再用闸门拦第二次。
        return []
    issues: list[GateIssue] = []
    # 改动 26（2026-12-10）：核心词 = 一级类目**全名**，不再用族共享词。
    # 否则「天花板挂饰」下的二级会写成「…挂饰」，把「天花板」丢掉。
    default_core = plan.category.level1
    for level, name in (("二级", plan.category.level2), ("三级", plan.category.level3)):
        if not name:
            continue
        for item in check_naming(
            name, core_word=default_core, rules=rules, allow_plus=False
        ):
            issues.append(
                GateIssue(
                    f"GATE_NAMING_{item.code}",
                    f"{level}「{name}」：{item.message}",
                    product_name=plan.draft.product_name,
                )
            )
    return issues


def check_plan(
    plan: ClassificationPlan,
    *,
    index: CategoryIndex,
    rules: Ruleset,
) -> tuple[GateIssue, ...]:
    """校验单个产品。

    Args:
        plan: 分类计划。
        index: 类目知识库。
        rules: 规则视图。

    Returns:
        问题元组；空元组表示通过。
    """
    return check_batch([plan], index=index, rules=rules)


def check_batch(
    plans: Sequence[ClassificationPlan],
    *,
    index: CategoryIndex,
    rules: Ruleset,
    report: RunReport | None = None,
    raw_count: int | None = None,
) -> tuple[GateIssue, ...]:
    """校验一批产品，并做批次级数量守恒检查。

    Args:
        plans: 本次产出的全部分类计划。
        index: 类目知识库。
        rules: 规则视图。
        report: 运行报告；给了才做数量守恒校验。
        raw_count: 去重前的产品数；给了才做数量守恒校验。

    Returns:
        问题元组；空元组表示全过。
    """
    paths = path_keys(index)
    core_of, _counts = core_map(rules, index.level1_names)
    issues: list[GateIssue] = []
    for plan in plans:
        issues.extend(_plan_issues(plan, paths, core_of, rules))
    if report is not None and raw_count is not None:
        issues.extend(_count_issues(report, raw_count, len(plans)))
    return tuple(issues)


def _plan_issues(
    plan: ClassificationPlan,
    paths: set[tuple[str, str, str]],
    core_of: dict[str, tuple[str, str]],
    rules: Ruleset,
) -> list[GateIssue]:
    """单个产品的全部闸门检查。

    Args:
        plan: 分类计划。
        paths: 现有类目路径集合。
        core_of: 类目 → (core, qualifier)。
        rules: 规则视图。

    Returns:
        问题列表。
    """
    issues: list[GateIssue] = []
    if plan.decision in _WRITABLE_DECISIONS and plan.category is None:
        issues.append(
            GateIssue(
                "GATE_NO_CATEGORY",
                f"决策为 {plan.decision.value} 但没有类目结论",
                product_name=plan.draft.product_name,
            )
        )
    key = _path_key(plan)
    if plan.decision is Decision.REUSED and key is not None and not _path_exists(key, paths):
        label = " > ".join(part for part in key if part)
        issues.append(
            GateIssue(
                "GATE_PATH_NOT_FOUND",
                f"标记为复用，但「{label}」不在现有类目集合里",
                product_name=plan.draft.product_name,
            )
        )
    issues.extend(_bundle_issues(plan))
    issues.extend(_naming_issues(plan, core_of, rules))
    return issues


def _count_issues(report: RunReport, raw_count: int, plan_count: int) -> list[GateIssue]:
    """批次数量守恒：原始 = 去重 + 计划 + 未处理。

    Args:
        report: 运行报告。
        raw_count: 去重前的产品数。
        plan_count: 本次计划数。

    Returns:
        问题列表（0 或 1 条）。
    """
    expected = report.deduped + plan_count + len(report.unprocessed)
    if raw_count == expected:
        return []
    return [
        GateIssue(
            "GATE_COUNT_MISMATCH",
            f"数量不守恒：原始 {raw_count} ≠ 去重 {report.deduped} + 计划 {plan_count} "
            f"+ 未处理 {len(report.unprocessed)}",
        )
    ]
