"""把一轮「定时任务」的结果拼成一条群提醒文案（按操作人分组）。

只负责拼文本，不发消息、不查群成员（open_id 由调用方先查好传进来）。
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from ..models import ClassificationPlan, UnprocessedItem

__all__ = ["compose_message"]

_DECISION_LABELS = {
    "reused": "复用已有",
    "propose_lower_level": "建议新建",
    "needs_review": "待复核",
    "unclassified": "未分类",
    "duplicate": "与表内重复",
}
_DEFAULT_MAX_CHARS = 4000
_FALLBACK_OPERATOR = "（未填操作人）"
_DRY_NOTE = "本次只试算，未写入表"


def _mention(name: str, open_ids: Mapping[str, str]) -> str:
    """拼 @ 文本：查得到 open_id 就真 @，否则只写名字。"""
    open_id = str(open_ids.get(name) or "").strip()
    if open_id:
        return f'<at user_id="{open_id}"></at>'
    return f"@{name}" if name else _FALLBACK_OPERATOR


def _plan_line(plan: ClassificationPlan, *, notes: Sequence[str] = ()) -> str:
    """一个产品的建议类目一行文本（warnings、提示逐条缩进跟一行）。"""
    decision = _DECISION_LABELS.get(plan.decision.value, plan.decision.value)
    label = plan.category.label() if plan.category else "（无建议）"
    lines = [f"· {plan.draft.product_name} → {label}（{decision}）"]
    for warning in plan.warnings:
        lines.append(f"    ⚠ {warning}")
    for note in notes:
        lines.append(f"    ⚠ {note}")
    return "\n".join(lines)


def _operator_of(
    plan: ClassificationPlan, operators: Mapping[Any, str], fallback: str
) -> tuple[str, bool]:
    """这条建议该找谁核对：先按分类表行号查（两边品名不一致，不能当键）。

    Returns:
        `(负责人姓名, 是否因为没填负责人而退回默认)`。
    """
    for row in plan.matched_rows or plan.group_rows:
        name = str(operators.get(row) or "").strip()
        if name:
            return name, False
    name = str(operators.get(plan.draft.product_name) or "").strip()
    if name:
        return name, False
    return fallback, True


def compose_message(
    *,
    plans: Sequence[ClassificationPlan],
    unprocessed: Sequence[UnprocessedItem],
    missing: Mapping[str, str],
    operators: Mapping[Any, str],
    open_ids: Mapping[str, str] | None = None,
    default_mention: str = "徐鑫玲",
    max_chars: int = _DEFAULT_MAX_CHARS,
    write_note: str = _DRY_NOTE,
    synonym_notes: Mapping[str, str] | None = None,
) -> str:
    """拼群提醒文案。

    Args:
        plans: 本轮给出的建议类目。
        unprocessed: 未处理清单（缺采购表、视觉/判定失败）。
        missing: 产品名 → 「缺采购对接表」等预检失败原因。
        operators: 产品名 → 操作人姓名（来自分类表 A 列）。
        open_ids: 姓名 → open_id；查不到就退化成只写名字。
        default_mention: 操作人没填时 @ 谁。
        max_chars: 文案长度上限（超了截断尾部）。
        synonym_notes: 产品名 → 「疑似近义」告警（新建一级且与现有一级相似时）。

    Returns:
        群消息正文（纯文本，可含 `<at>`）。
    """
    ids = dict(open_ids or {})
    notes_map = dict(synonym_notes or {})
    grouped: dict[str, list[str]] = {}
    for plan in plans:
        name, missing_operator = _operator_of(plan, operators, default_mention)
        notes: list[str] = []
        if missing_operator:
            notes.append(f"分类表 A 列未填负责人，已 @{name}")
        extra = str(notes_map.get(plan.draft.product_name) or "")
        if extra:
            notes.append(extra)
        grouped.setdefault(name, []).append(_plan_line(plan, notes=notes))

    pending_names: set[str] = {plan.draft.product_name for plan in plans}
    pending_names.update(item.product_name for item in unprocessed if item.product_name)
    pending_names.update(missing)
    lines: list[str] = [
        f"【产品分类表】发现 {len(pending_names)} 个待分类新品（{write_note}）"
    ]
    for operator, items in grouped.items():
        lines.append("")
        lines.append(f"{_mention(operator, ids)} 请核对以下建议类目：")
        lines.extend(items)

    problems = [f"· {name}：{reason}" for name, reason in missing.items()]
    problems.extend(
        f"· {item.product_name or _FALLBACK_OPERATOR}：{item.reason}"
        for item in unprocessed
        if item.product_name not in missing
    )
    if problems:
        lines.append("")
        lines.append("无法给出建议（需人工补）：")
        lines.extend(problems)

    text = "\n".join(lines).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 20].rstrip() + "\n……（内容过长已截断）"
    return text


def operator_map(groups: Sequence[Any]) -> dict[Any, str]:
    """从 `PendingGroup` 列表里抽「分类表行号 → 操作人」。

    不用品名做键：分类表 H 列（`jollylife-JO-…27版`）与采购表/草稿里的品名
    （`红色中国新年纸扇`）并不一致，拿品名查会全部落空→全部 @ 默认负责人。
    """
    out: dict[Any, str] = {}
    for group in groups:
        for row in getattr(group, "rows", ()) or ():
            out[row] = group.operator
    return out
