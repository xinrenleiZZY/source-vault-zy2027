"""品名检查的两条消息文案（纯函数）：小时群提醒 + 17:40 汇总私聊。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..models.name_check import NameIssue
from .leaf_rules import NO_LEAF_REASON

__all__ = ["MAX_LISTED", "issue_message", "summary_message"]

# 群消息最多列 10 条，超出写「…等 N 个」。
MAX_LISTED = 10
_NO_DEVELOPER = "（未填开发）"


def _item_line(item: NameIssue) -> str:
    """一条问题品名 + 不合格原因。"""
    reason = item.reason.strip() or NO_LEAF_REASON
    return f"· 第{item.index}条 {item.product_name}（原因：{reason}）"


def _mention(name: str, open_ids: Mapping[str, str], fallback: str) -> str:
    """拼 @ 文本：查到 open_id 就真 @，否则退回纯文本 `@姓名`。"""
    target = name or fallback
    if not target:
        return ""
    open_id = str(open_ids.get(target) or "").strip()
    return f'<at user_id="{open_id}"></at>' if open_id else f"@{target}"


def _group_head(developer: str, open_ids: Mapping[str, str], fallback: str) -> str:
    """分组标题：`<at>`/`@姓名` 已含姓名，不再重复拼；开发为空时标注。"""
    if developer:
        return _mention(developer, open_ids, fallback) or developer
    who = _mention("", open_ids, fallback)
    return f"{who}{_NO_DEVELOPER}" if who else _NO_DEVELOPER


def _group_by_developer(
    issues: Sequence[NameIssue],
) -> dict[str, list[NameIssue]]:
    """按开发人员分组（保持首次出现顺序）。"""
    groups: dict[str, list[NameIssue]] = {}
    for issue in issues:
        groups.setdefault(issue.developer.strip(), []).append(issue)
    return groups


def issue_message(
    issues: Sequence[NameIssue],
    *,
    open_ids: Mapping[str, str],
    default_mention: str = "",
    link: str = "",
    max_listed: int = MAX_LISTED,
) -> str:
    """拼小时群提醒（按开发分组 `@` 人；空清单返回空串）。

    Args:
        issues: 本轮不合格的品名。
        open_ids: 姓名 → open_id（查不到退化成 `@姓名`）。
        default_mention: 开发列为空时 `@` 谁。
        link: 产品分类表链接（空则不附）。
        max_listed: 最多列几条品名。

    Returns:
        消息正文；没有问题时返回空串。
    """
    if not issues:
        return ""
    lines = [f"【新品分配表品名检查】有 {len(issues)} 个品名不合格，请及时修改："]
    shown = 0
    for developer, items in _group_by_developer(issues).items():
        lines.append("")
        lines.append(_group_head(developer, open_ids, default_mention))
        for item in items:
            if shown >= max_listed:
                break
            lines.append(_item_line(item))
            shown += 1
    if len(issues) > shown:
        lines.append(f"…等 {len(issues)} 个")
    if link:
        lines.append(f"新品分配表：{link}")
    return "\n".join(lines)


def summary_message(day: str, issues: Sequence[NameIssue], *, link: str = "") -> str:
    """拼 17:40 汇总（按开发分组，只列行号 + 品名；空清单返回空串）。

    Args:
        day: 汇总日期 `YYYY-MM-DD`。
        issues: 当天累计的不合格品名（已去重）。
        link: 新品分配表链接（空则不附）。

    Returns:
        汇总正文；没有问题返回空串。
    """
    if not issues:
        return ""
    lines = [
        f"【新品分配表品名检查 · {day} 汇总】当天共 {len(issues)} 个品名不合格："
    ]
    for developer, items in _group_by_developer(issues).items():
        lines.append("")
        lines.append(f"开发：{developer or _NO_DEVELOPER}（{len(items)} 个）")
        for item in items:
            lines.append(f"· 第{item.index}条 {item.product_name}")
    if link:
        lines.append("")
        lines.append(f"新品分配表：{link}")
    return "\n".join(lines)
