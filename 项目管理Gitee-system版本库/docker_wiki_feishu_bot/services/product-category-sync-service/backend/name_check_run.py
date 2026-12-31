"""新品分配表品名检查的用例编排（每小时检查 + 17:40 汇总）。

- `check_names(dry_run=None)`：读新品分配表 + 产品分类表 → 找不合格品名 → 发群 `@` 开发。
- `daily_summary(dry_run=None)`：把当天累计的问题汇总私聊给 `REVIEW_OPEN_ID`（与审核提醒共用）。

当日状态：`<work>/name_check/state_<YYYY-MM-DD>.json`（`record_id → 首次发现时间`）。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Mapping

from .clients.assign_table import AssignTableReader
from .clients.chat_members import ChatMemberDirectory
from .clients.notifier import ChatNotifier, DirectNotifier
from .clients.portal import build_clients
from .models.name_check import CheckOutcome, NameIssue, SummaryOutcome
from .pipelines.leaf_rules import category_rows
from .pipelines.leaf_rules import check_names as scan_names
from .pipelines.leaf_rules import leaf_categories
from .pipelines.name_check_message import issue_message, summary_message
from .plugin_env import ROOT, read_env, work_root
from .schedule_run import EnvContext
from .utils.logkit import make_logger
from .utils.sheet_cells import fill_merges

__all__ = ["check_names", "daily_summary"]

_DEFAULT_START_INDEX = 695
_DEFAULT_NAME_FIELD = "新品品名"
_DEFAULT_DEV_FIELD = "开发"


def _ctx(env_path: Path | None) -> EnvContext:
    """读环境（`.env` + 平台保存的配置）。"""
    return EnvContext(read_env(env_path or (ROOT / ".env")))


def _start_index(ctx: EnvContext) -> int:
    """起始记录序号（默认 695）；填坏了回落默认值。"""
    raw = (ctx.config("ASSIGN_START_INDEX") or "").strip()
    try:
        return max(1, int(raw)) if raw else _DEFAULT_START_INDEX
    except ValueError:
        return _DEFAULT_START_INDEX


def _scan(clients: Any, ctx: EnvContext) -> tuple[int, tuple[NameIssue, ...]]:
    """读两张表并检查品名。

    Returns:
        `(检查的品名条数, 不合格清单)`。

    Raises:
        ValueError: 缺少 `LEAF_TABLE_URL` / `ASSIGN_TABLE_URL`。
        IndexError: 分类表里没有工作表。
    """
    leaf_url = (ctx.config("LEAF_TABLE_URL") or "").strip()
    assign_url = (ctx.config("ASSIGN_TABLE_URL") or "").strip()
    if not leaf_url or not assign_url:
        raise ValueError("缺少配置：LEAF_TABLE_URL / ASSIGN_TABLE_URL")
    document = clients.reader.read(leaf_url)
    if not getattr(document, "tables", None):
        raise IndexError(f"产品分类表没有工作表：{leaf_url}")
    table = document.tables[0]
    grid = [list(row) for row in table.values]
    fill_merges(grid, (table.metadata or {}).get("merges") or [])
    leaves = leaf_categories(grid)
    records = AssignTableReader(clients.reader.api).records(
        assign_url,
        name_field=(ctx.config("ASSIGN_NAME_FIELD") or _DEFAULT_NAME_FIELD).strip(),
        dev_field=(ctx.config("ASSIGN_DEV_FIELD") or _DEFAULT_DEV_FIELD).strip(),
    )
    return scan_names(
        records, leaves, start_index=_start_index(ctx), rows=category_rows(grid)
    )


def _state_path(day: str) -> Path:
    """当天状态文件路径。"""
    return work_root() / "name_check" / f"state_{day}.json"


def _load_state(day: str) -> dict[str, dict[str, Any]]:
    """读当天状态（文件缺失/坏了返回空字典）。"""
    try:
        data = json.loads(_state_path(day).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(day: str, state: Mapping[str, Any]) -> None:
    """写当天状态（写不进去也不影响本轮结果）。"""
    path = _state_path(day)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        return


def _merge_state(
    state: Mapping[str, Mapping[str, Any]], issues: tuple[NameIssue, ...], *, now: str
) -> dict[str, dict[str, Any]]:
    """把本轮问题并进当天状态：同一 `record_id` 保留首次发现时间。"""
    merged = {key: dict(value) for key, value in state.items()}
    for issue in issues:
        entry = merged.setdefault(issue.record_id, {"first_seen_at": now})
        entry.update(
            index=issue.index,
            product_name=issue.product_name,
            developer=issue.developer,
            reason=issue.reason,
        )
    return merged


def _issues_from_state(state: Mapping[str, Mapping[str, Any]]) -> tuple[NameIssue, ...]:
    """当天状态 → 问题清单（按记录序号升序）。"""
    issues = [
        NameIssue(
            record_id=record_id,
            index=int(item.get("index") or 0),
            product_name=str(item.get("product_name") or ""),
            developer=str(item.get("developer") or ""),
            reason=str(item.get("reason") or ""),
            first_seen_at=str(item.get("first_seen_at") or ""),
        )
        for record_id, item in state.items()
        if str(item.get("product_name") or "").strip() and int(item.get("index") or 0) >= 1
    ]
    return tuple(sorted(issues, key=lambda item: item.index))


def _open_ids(
    clients: Any, chat_id: str, issues: tuple[NameIssue, ...], default_mention: str, *, preview: bool
) -> dict[str, str]:
    """本轮要 `@` 的姓名 → open_id（试算不查群成员）。"""
    names = {issue.developer.strip() for issue in issues if issue.developer.strip()}
    if default_mention:
        names.add(default_mention)
    if not names or preview:
        return {}
    directory = ChatMemberDirectory(clients.notify_api, chat_id)
    return {name: directory.open_id(name) for name in names}


def _dump_json(name: str, payload: Mapping[str, Any]) -> None:
    """把本轮结果写进 `<work>/name_check/<name>`（页面与排障用）。"""
    path = work_root() / "name_check" / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        return


def _dump_check(outcome: CheckOutcome) -> None:
    """品名检查的一轮摘要。"""
    _dump_json(
        "last_run.json",
        {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "checked": outcome.checked,
            "issues": len(outcome.issues),
            "notified": outcome.notified,
            "silent": outcome.silent,
            "dry_run": outcome.dry_run,
            "message": outcome.message,
        },
    )


def _dump_summary(outcome: SummaryOutcome) -> None:
    """品名汇总的一轮摘要。"""
    _dump_json(
        "summary_last_run.json",
        {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "day": outcome.day,
            "total": len(outcome.issues),
            "dm_notified": outcome.dm_notified,
            "silent": outcome.silent,
            "dry_run": outcome.dry_run,
            "message": outcome.message,
        },
    )


def check_names(env_path: Path | None = None, dry_run: bool | None = None) -> CheckOutcome:
    """跑一轮品名检查：读表 → 找不合格 → 发群 `@` 对应开发（0 条静默）。

    Args:
        env_path: `.env` 路径；None 用项目根的。
        dry_run: True = 只预览（不查群成员、不发群、不写当天状态）。

    Returns:
        本轮结果。
    """
    preview = bool(dry_run)
    logger = make_logger(None, name="name-check")
    ctx = _ctx(env_path)
    clients = build_clients(ctx)
    checked, issues = _scan(clients, ctx)
    if not issues:
        logger.info("品名检查通过", checked=checked)
        outcome = CheckOutcome(checked=checked, silent=True, dry_run=preview)
        _dump_check(outcome)
        return outcome
    chat_id = (ctx.config("NAME_CHECK_CHAT_ID") or ctx.config("ALERT_CHAT_ID")).strip()
    default_mention = (
        ctx.config("NAME_CHECK_DEFAULT_MENTION") or ctx.config("DEFAULT_MENTION_NAME")
    ).strip()
    message = issue_message(
        issues,
        open_ids=_open_ids(clients, chat_id, issues, default_mention, preview=preview),
        default_mention=default_mention,
        link=(ctx.config("ASSIGN_TABLE_URL") or "").strip(),
    )
    sent = ""
    if not preview:
        sent = ChatNotifier(clients.notify_api, chat_id, logger=logger).send(message)
        day = time.strftime("%Y-%m-%d")
        state = _merge_state(_load_state(day), issues, now=time.strftime("%Y-%m-%d %H:%M:%S"))
        _save_state(day, state)
    outcome = CheckOutcome(
        checked=checked,
        issues=issues,
        notified=bool(sent),
        dry_run=preview,
        message=message,
    )
    logger.info(
        "品名检查", checked=checked, issues=len(issues), notified=outcome.notified, dry_run=preview
    )
    _dump_check(outcome)
    return outcome


def daily_summary(env_path: Path | None = None, dry_run: bool | None = None) -> SummaryOutcome:
    """把当天累计的问题汇总私聊给 `REVIEW_OPEN_ID`（0 条静默）。

    Args:
        env_path: `.env` 路径；None 用项目根的。
        dry_run: True = 只预览（不私聊）。

    Returns:
        汇总结果。
    """
    preview = bool(dry_run)
    logger = make_logger(None, name="name-check")
    ctx = _ctx(env_path)
    clients = build_clients(ctx)
    day = time.strftime("%Y-%m-%d")
    issues = _issues_from_state(_load_state(day))
    if not issues:
        logger.info("当天没有不合格品名，静默退出", day=day)
        outcome = SummaryOutcome(day=day, silent=True, dry_run=preview)
        _dump_summary(outcome)
        return outcome
    open_id = (ctx.config("REVIEW_OPEN_ID") or "").strip()
    message = summary_message(day, issues, link=(ctx.config("ASSIGN_TABLE_URL") or "").strip())
    sent = ""
    if not preview:
        sent = DirectNotifier(clients.notify_api, open_id, logger=logger).send(message)
    outcome = SummaryOutcome(
        day=day, issues=issues, dm_notified=bool(sent), dry_run=preview, message=message
    )
    logger.info(
        "品名检查汇总", day=day, total=len(issues), dm_notified=outcome.dm_notified, dry_run=preview
    )
    _dump_summary(outcome)
    return outcome
