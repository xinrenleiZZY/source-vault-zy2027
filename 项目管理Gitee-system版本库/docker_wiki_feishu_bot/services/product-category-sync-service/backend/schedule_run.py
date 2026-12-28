"""定时任务核心：读分类表 → 找待分类新品 → 下采购表 → 试算判定 → 群提醒。

**不依赖离线工具平台**（不 import `adapter` / `api` / `hzx_tool_sdk` / flask）：
配置从项目根 `.env` 读，客户端用 `build_clients(EnvContext)` 装配。
只试算（不写回表），建议类目走群消息让人核对。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping

from .clients.analyzer import TwoStageAnalyzer
from .clients.chat_members import ChatMemberDirectory
from .clients.judge_llm import LlmJudge
from .clients.notifier import ChatNotifier
from .clients.portal import build_clients
from .clients.purchase_link import PurchaseLinkError, download_purchase_xlsx
from .clients.vision_dify import DifyVision
from .pipelines.draft_loader import load_draft
from .pipelines.gate import check_batch
from .pipelines.image_fallback import apply_fallback_images
from .pipelines.plan_builder import AnalyzerPort, build_plans
from .pipelines.round_writeback import write_fields, write_note, write_round
from .pipelines.row_fill import fill_blank_cells
from .pipelines.ruleset import load_rules
from .pipelines.schedule_summary import compose_message, operator_map
from .pipelines.synonym_pending import notes_of, record_new_level1
from .pipelines.taxonomy_index import PendingGroup, TaxonomySnapshot, load_taxonomy
from .plugin_env import read_env, work_root
from .utils.file_log import (
    log_round,
    new_round_id,
    open_round_logger,
    plan_brief,
    purge_old,
    write_run_detail,
)
from .utils.logkit import make_logger
from .utils.secrets import expand_env

__all__ = ["EnvContext", "ScheduleOutcome", "read_env", "run_once"]

ROOT = Path(__file__).resolve().parent.parent
_WORK = work_root()
_DOWNLOADS = _WORK / "schedule_downloads"
_IMAGES = _WORK / "schedule_images"
_LOGS = _WORK / "logs"
_RUNS = _WORK / "runs"
_LAST_RUN = _WORK / "schedule_last_run.json"
_KEEP_DAYS = 30
_DEFAULT_MENTION = "徐鑫玲"
_DRAFT_ERRORS = (OSError, ValueError)


@dataclass(frozen=True)
class EnvContext:
    """最小 `ctx` 替身：只提供 `config(key, default)`（值来自 `.env`）。"""

    values: Mapping[str, str]

    def config(self, key: str, default: Any = "") -> str:
        """按大写键名取值并展开 `${VAR}`；取不到返回 default。"""
        value = self.values.get(str(key).strip().upper())
        if value is None:
            return str(default)
        return expand_env(str(value)).strip()


@dataclass(frozen=True)
class ScheduleOutcome:
    """一轮定时任务的结果摘要。"""

    pending: int = 0
    plans: int = 0
    unprocessed: int = 0
    missing: int = 0
    notified: bool = False
    silent: bool = False
    message: str = ""


def _analyzer(
    clients: Any, rules: Any, logger: Any = None, index: Any = None
) -> AnalyzerPort | None:
    """配了 Dify + DeepSeek 才造分析器，否则 None（全部进未处理）。"""
    if clients.dify is None or clients.llm is None:
        return None
    focus_map = rules.classifier.get("focus_by_level1", {}) or {}
    return TwoStageAnalyzer(
        DifyVision(clients.dify, focus_map=focus_map, logger=logger),
        LlmJudge(clients.llm, logger=logger, rules=rules, index=index),
        logger=logger,
    )


def _fetch_drafts(
    groups: list[PendingGroup],
    *,
    clients: Any,
    logger: Any,
) -> tuple[dict[str, Any], dict[str, str], dict[int, str]]:
    """逐行下载采购对接表并解析成草稿。

    Args:
        groups: 待处理产品行（含品名为空、靠采购链接的行）。
        clients: `PortalClients`。
        logger: 日志器。

    Returns:
        `(产品名 → 草稿, 标签 → 失败原因, 行号 → 采购表产品名)`。
    """
    generic = list(load_rules().classifier.get("generic_bundle_words", []))
    drafts: dict[str, Any] = {}
    failed: dict[str, str] = {}
    row_names: dict[int, str] = {}
    for group in groups:
        name = group.product_name.strip()
        label = name or f"第{group.rows[0]}行"
        if not group.purchase_url:
            failed[label] = "缺采购对接表（表里 L 列没有链接）"
            continue
        try:
            path = download_purchase_xlsx(group.purchase_url, _DOWNLOADS)
        except PurchaseLinkError as exc:
            failed[label] = f"采购对接表下载失败：{exc}"
            continue
        try:
            draft = load_draft(path, image_dir=_IMAGES, generic_words=generic)
        except _DRAFT_ERRORS as exc:
            failed[label] = f"采购对接表解析失败：{exc}"
            logger.warning(f"{label}：{failed[label]}")
            continue
        drafts[name or draft.product_name] = draft
        row_names[group.rows[0]] = draft.product_name
    return drafts, failed, row_names


def _mention_ids(
    api: Any,
    chat_id: str,
    names: set[str],
    *,
    logger: Any,
) -> dict[str, str]:
    """按姓名批量查 open_id（查不到返回空串，不 @）。"""
    directory = ChatMemberDirectory(api, chat_id, logger=logger)
    return {name: directory.open_id(name) for name in names if name}


def _dump_last_run(outcome: ScheduleOutcome) -> None:
    """把本轮摘要写进 `_work/schedule_last_run.json`（便于排障）。"""
    payload = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pending": outcome.pending,
        "plans": outcome.plans,
        "unprocessed": outcome.unprocessed,
        "missing": outcome.missing,
        "notified": outcome.notified,
        "silent": outcome.silent,
        "message": outcome.message,
    }
    try:
        _WORK.mkdir(parents=True, exist_ok=True)
        _LAST_RUN.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        return


def run_once(env_path: Path | None = None, dry_run: bool | None = None) -> ScheduleOutcome:
    """跑一轮：没新品就静默；有新品就试算判定并发群提醒。

    Args:
        env_path: `.env` 路径；None 用项目根的。
        dry_run: 强制覆盖 `.env` 的 `DRY_RUN`；None = 按 `.env`（页面「模拟执行」传 True）。

    Returns:
        本轮结果摘要。
    """
    round_id = new_round_id()
    purge_old(_LOGS, _RUNS, days=_KEEP_DAYS)
    logger = open_round_logger(_LOGS, round_id, mirror=make_logger(None, name="schedule"))
    values = read_env(env_path or (ROOT / ".env"))
    if dry_run is not None:
        values["DRY_RUN"] = "true" if dry_run else "false"
    ctx = EnvContext(values)
    clients = build_clients(ctx)
    snapshot = load_taxonomy(clients)
    groups = [
        g for g in snapshot.pending_groups if g.product_name.strip() or g.purchase_url.strip()
    ]
    if not groups:
        logger.info("没有待分类新品，静默退出")
        outcome = ScheduleOutcome(silent=True)
        _dump_last_run(outcome)
        _write_detail(round_id, {"round": round_id, "silent": True})
        return outcome
    logger.info(f"开始本轮：待分类 {len(groups)} 个")

    drafts, failed, row_names = _fetch_drafts(groups, clients=clients, logger=logger)
    groups = [replace(g, product_name=row_names.get(g.rows[0], g.product_name)) for g in groups]
    narrowed = replace(snapshot, pending_groups=tuple(groups))
    drafts = apply_fallback_images(
        drafts, narrowed, media=clients.media, image_dir=_IMAGES, logger=logger
    )
    rules = load_rules()
    plans, unprocessed = build_plans(
        narrowed,
        drafts,
        rules=rules,
        analyzer=_analyzer(clients, rules, logger, narrowed.index),
        logger=logger,
    )
    issues = check_batch(list(plans), index=narrowed.index, rules=rules)
    for issue in issues:
        failed.setdefault(issue.product_name or "（未知）", f"闸门：{issue.message}")
    synonym_rows = record_new_level1(
        plans, index=narrowed.index, path=_WORK / "synonyms_pending.jsonl"
    )
    synonym_notes = notes_of(synonym_rows)

    report, blocked = write_round(
        clients, plans, issues, rules=rules, dry_run=clients.dry_run
    )
    writeback_fields = write_fields(report, blocked, dry_run=clients.dry_run)
    logger.info("写回", **writeback_fields)
    fills = fill_blank_cells(
        clients, groups=groups, drafts=drafts, rules=rules,
        dry_run=clients.dry_run, logger=logger,
    )

    message = compose_message(
        plans=plans,
        unprocessed=unprocessed,
        missing=failed,
        operators=operator_map(groups),
        open_ids=_mention_ids(
            clients.reader.api,
            ctx.config("ALERT_CHAT_ID"),
            {g.operator or _DEFAULT_MENTION for g in groups} | {_DEFAULT_MENTION},
            logger=logger,
        ),
        default_mention=ctx.config("DEFAULT_MENTION_NAME") or _DEFAULT_MENTION,
        write_note=write_note(report, blocked, dry_run=clients.dry_run),
        synonym_notes=synonym_notes,
    )
    notifier = ChatNotifier(clients.reader.api, ctx.config("ALERT_CHAT_ID"), logger=logger)
    sent = notifier.send(message)
    outcome = ScheduleOutcome(
        pending=len(groups),
        plans=len(plans),
        unprocessed=len(unprocessed),
        missing=len(failed),
        notified=bool(sent),
        message=message,
    )
    _dump_last_run(outcome)
    log_round(logger, plans, unprocessed, failed)
    logger.info(
        "本轮结束",
        pending=outcome.pending,
        plans=outcome.plans,
        unprocessed=outcome.unprocessed,
        missing=outcome.missing,
        notified=outcome.notified,
    )
    _write_detail(
        round_id,
        {
            "round": round_id,
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "pending": outcome.pending,
            "plans": [plan_brief(plan) for plan in plans],
            "unprocessed": [
                {"product": item.product_name, "stage": item.stage, "reason": item.reason}
                for item in unprocessed
            ],
            "missing": dict(failed),
            "notified": outcome.notified,
            "writeback": writeback_fields,
            "fills": fills.as_fields(),
            "message": message,
        },
    )
    return outcome


def _write_detail(round_id: str, payload: Mapping[str, Any]) -> None:
    """写本轮明细快照；写不进去也不影响本轮结果。"""
    try:
        write_run_detail(_RUNS, round_id, payload)
    except OSError:
        return
