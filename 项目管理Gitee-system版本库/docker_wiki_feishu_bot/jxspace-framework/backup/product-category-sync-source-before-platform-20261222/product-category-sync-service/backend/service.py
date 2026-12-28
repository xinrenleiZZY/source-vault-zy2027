"""编排：读表 → 找采购表 → 解析 → 召回 → 分析 → 闸门 → 写回。

`analyzer` 是 AI 判断的注入点（契约见 `pipelines/plan_builder.py`）。不注入时
不调任何外部模型，所有产品进「未处理」，链路照样能跑完 —— 没有 Dify 端点也能
验证前面每一环。

只处理 `pending_groups`（C 列一级为空的组）；表里已有类目的行**不碰**（方案 §9.9）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .models import ClassificationPlan, ProductDraft, RunReport
from .pipelines.draft_loader import load_draft
from .pipelines.gate import GateIssue, check_batch
from .pipelines.image_fallback import apply_fallback_images
from .pipelines.match_input import match_inputs
from .pipelines.plan_builder import AnalysisResult, AnalyzerPort, build_plans
from .pipelines.ruleset import Ruleset
from .pipelines.taxonomy_index import TaxonomySnapshot
from .pipelines.writeback import WritebackReport, build_columns, write_plans
from .utils.logkit import make_logger

__all__ = ["AnalysisResult", "AnalyzerPort", "RunOutcome", "run"]

_SPREADSHEET_SUFFIXES = frozenset({".xlsx", ".xlsm"})


@dataclass(frozen=True)
class RunOutcome:
    """一次运行的产物。

    Attributes:
        plans: 每个产品一条分类计划。
        report: 汇总计数。
        gate_issues: 闸门问题。
        writeback: 写回结果；没走到写回时为 None。
        matched: 产品名 → 采购表路径。
        unmatched: 没找到采购表的产品名。
    """

    plans: tuple[ClassificationPlan, ...] = ()
    report: RunReport | None = None
    gate_issues: tuple[GateIssue, ...] = ()
    writeback: WritebackReport | None = None
    matched: Mapping[str, Path] = field(default_factory=dict)
    unmatched: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        """闸门全过且回读无差异。"""
        if self.gate_issues:
            return False
        return self.writeback is None or self.writeback.ok


def _load_drafts(
    matched: Mapping[str, Path],
    *,
    image_dir: Path,
    generic: Sequence[str],
) -> dict[str, ProductDraft]:
    """把「产品名 → 采购表路径」逐个解析成草稿。

    单份文件坏了只跳过它自己，不让整批停下 —— 一份 xlsx 里多一个空行
    不该导致另外 11 个产品全部不处理。

    Args:
        matched: 产品名 → 采购表路径。
        image_dir: 产品图导出目录。
        generic: 泛化词表（用于剔除「配件」这类空话）。

    Returns:
        产品名 → 草稿（解析失败的键不在结果里）。
    """
    drafts: dict[str, ProductDraft] = {}
    for name, path in matched.items():
        drafts[name] = load_draft(path, image_dir=image_dir, generic_words=list(generic))
    return drafts


def _writeback(
    clients: Any,
    plans: Sequence[ClassificationPlan],
    issues: Sequence[GateIssue],
    *,
    rules: Ruleset,
    dry_run: bool,
) -> WritebackReport | None:
    """闸门干净时才写回；闸门有任何问题一律不写。

    Args:
        clients: `PortalClients`。
        plans: 分类计划。
        issues: 闸门问题。
        rules: 规则视图。
        dry_run: 是否只试算。

    Returns:
        写回结果；闸门不干净或没有可写内容时为 None。
    """
    if not plans or issues:
        return None
    columns = build_columns(list(plans), rules=rules)
    if not any(column.cells for column in columns):
        return None
    document = clients.reader.read(clients.table_url)
    return write_plans(
        clients.writer,
        document=document,
        columns=columns,
        rules=rules,
        dry_run=dry_run,
    )


def _match_files(
    snapshot: TaxonomySnapshot, input_files: Sequence[Path]
) -> tuple[Mapping[str, Path], list[str]]:
    """按产品名把待处理的独立产品行对到采购表文件。

    门户给的是**文件列表**（用户勾了哪几个就是哪几个），本地跑时才常是目录，
    所以这里只过滤不做目录遍历 —— 展开目录 / 解 zip 是 `adapter` 的事。

    Args:
        snapshot: 类目快照（提供待处理产品行的品名）。
        input_files: 候选文件列表。

    Returns:
        `(产品名 → 路径, 未匹配的产品名)`。
    """
    names = [group.product_name for group in snapshot.pending_groups]
    files = [
        p
        for p in sorted(input_files)
        if p.suffix.lower() in _SPREADSHEET_SUFFIXES and not p.name.startswith("~$")
    ]
    return match_inputs(names, files)


def _report(
    plans: Sequence[ClassificationPlan],
    unprocessed: Sequence[Any],
    *,
    unmatched: Sequence[str],
    analyzer: AnalyzerPort | None,
) -> RunReport:
    """汇总计数。

    Args:
        plans: 分类计划。
        unprocessed: 未处理明细。
        unmatched: 没匹配到采购表的产品名。
        analyzer: AI 判断入口（用于计 `dify_calls`）。

    Returns:
        运行报告。
    """
    return RunReport.from_plans(
        list(plans),
        unprocessed=unprocessed,
        skipped_groups=len(unmatched),
        dify_calls=len(plans) if analyzer is not None else 0,
    )


def _prepare(
    snapshot: TaxonomySnapshot,
    *,
    input_files: Sequence[Path],
    image_dir: Path,
    rules: Ruleset,
    logger: Any,
) -> tuple[dict[str, ProductDraft], Mapping[str, Path], list[str]]:
    """匹配采购表并解析成草稿。

    Args:
        snapshot: 类目快照。
        input_files: 候选文件列表（已由 adapter 展开目录 / 解过 zip）。
        image_dir: 产品图导出目录。
        rules: 规则视图（取泛化词表）。
        logger: 日志器。

    Returns:
        `(drafts, matched, unmatched)`。
    """
    matched, unmatched = _match_files(snapshot, input_files)
    logger.info(
        f"待处理产品行 {len(snapshot.pending_groups)} 个，匹配到采购表 {len(matched)} 个"
    )
    drafts = _load_drafts(
        matched,
        image_dir=image_dir,
        generic=rules.classifier.get("generic_bundle_words", []),
    )
    return drafts, matched, unmatched


def run(
    context: Any,
    *,
    clients: Any,
    snapshot: TaxonomySnapshot,
    rules: Ruleset,
    input_files: Sequence[Path],
    image_dir: Path,
    analyzer: AnalyzerPort | None = None,
    dry_run: bool = True,
) -> RunOutcome:
    """跑完整链路。

    Args:
        context: 平台上下文（用于日志与配置）。
        clients: `PortalClients`（reader / writer）。
        snapshot: 类目快照。
        rules: 规则视图。
        input_files: 候选文件列表（已展开、已解压）。
        image_dir: 产品图导出目录。
        analyzer: AI 判断入口。
        dry_run: 写回是否只试算。

    Returns:
        运行产物。
    """
    logger = make_logger(context, name="service")
    drafts, matched, unmatched = _prepare(
        snapshot, input_files=input_files, image_dir=image_dir, rules=rules, logger=logger
    )
    drafts = apply_fallback_images(
        drafts, snapshot, media=clients.media, image_dir=image_dir, logger=logger
    )
    plans, unprocessed = build_plans(
        snapshot, drafts, rules=rules, analyzer=analyzer, logger=logger
    )
    report = _report(plans, unprocessed, unmatched=unmatched, analyzer=analyzer)
    issues = check_batch(list(plans), index=snapshot.index, rules=rules)
    writeback = _writeback(clients, plans, issues, rules=rules, dry_run=dry_run)
    logger.info(
        f"计划 {len(plans)} 条、未处理 {len(unprocessed)} 条、闸门问题 {len(issues)} 条"
    )
    return RunOutcome(
        plans=plans,
        report=report,
        gate_issues=issues,
        writeback=writeback,
        matched=matched,
        unmatched=tuple(unmatched),
    )
