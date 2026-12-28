"""把一轮里「闸门没拦」的产品写回分类表。

口径（2026-12-19 用户定）：某条被闸门拦住（如主题词违规）只跳过那一条，
其余通过的产品照常写 —— 否则一条永远拦着的产品会让整批永不落表。
"""

from __future__ import annotations

from typing import Any, Sequence

from ..models import ClassificationPlan
from .gate import GateIssue
from .ruleset import Ruleset
from .writeback import WritebackReport, build_columns, write_plans

__all__ = ["blocked_names", "write_fields", "write_note", "write_round"]

_DRY_NOTE = "本次只试算，未写入表"


def blocked_names(issues: Sequence[GateIssue]) -> set[str]:
    """闸门报了问题的产品名集合。

    Args:
        issues: `check_batch` 的产出。

    Returns:
        产品名集合（空 issue 时为空集）。
    """
    return {str(issue.product_name) for issue in issues if issue.product_name}


def write_round(
    clients: Any,
    plans: Sequence[ClassificationPlan],
    issues: Sequence[GateIssue],
    *,
    rules: Ruleset,
    dry_run: bool,
) -> tuple[WritebackReport | None, tuple[str, ...]]:
    """写回本轮可写的产品。

    Args:
        clients: `PortalClients`（用 `reader` / `writer` / `table_url`）。
        plans: 本轮全部分类计划。
        issues: 闸门问题（按产品名匹配，命中的产品不写）。
        rules: 规则视图。
        dry_run: 是否只试算。

    Returns:
        `(写回结果或 None, 被闸门跳过未写的产品名元组)`。
    """
    blocked = blocked_names(issues)
    skipped = tuple(p.draft.product_name for p in plans if p.draft.product_name in blocked)
    targets = [
        plan
        for plan in plans
        if plan.group_rows and plan.draft.product_name not in blocked
    ]
    if not targets:
        return None, skipped
    columns = build_columns(targets, rules=rules)
    if not any(column.cells for column in columns):
        return None, skipped
    document = clients.reader.read(clients.table_url)
    report = write_plans(
        clients.writer,
        document=document,
        columns=columns,
        rules=rules,
        dry_run=dry_run,
    )
    return report, skipped


def write_fields(
    report: WritebackReport | None, blocked: Sequence[str], *, dry_run: bool
) -> dict[str, Any]:
    """写回结果的落盘字段（日志与 `runs/<round>.json` 共用）。"""
    return {
        "dry_run": dry_run,
        "planned": report.planned if report else 0,
        "written": report.written if report else 0,
        "mismatches": report.mismatches if report else 0,
        "blocked_by_gate": list(blocked),
    }


def write_note(
    report: WritebackReport | None, blocked: Sequence[str], *, dry_run: bool
) -> str:
    """群消息头部那句「写没写」的说明。

    Args:
        report: `write_round` 的写回结果；None 表示没写。
        blocked: 被闸门拦住未写的产品名。
        dry_run: 是否只试算。

    Returns:
        一句话说明。
    """
    if dry_run:
        return _DRY_NOTE
    if report is None:
        note = "本次无可写入内容"
    else:
        note = f"已写入 {report.written} 格（计划 {report.planned}）"
        if report.mismatches:
            note += f"，回读发现 {report.mismatches} 处差异"
    if blocked:
        note += f"；{len(blocked)} 条被闸门拦住未写"
    return note
