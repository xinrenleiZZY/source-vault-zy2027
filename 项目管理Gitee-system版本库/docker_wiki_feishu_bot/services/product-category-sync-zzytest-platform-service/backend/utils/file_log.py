"""一轮定时任务的落盘日志：可读纯文本（一行一条）+ 每轮明细快照。

控制台日志在后台调度里没人看、也不留痕，所以关键事件另写一份到 `_work/logs/`；
每轮再把完整判定清单落到 `_work/runs/<round>.json`，便于回溯「当时为什么这么判」。
只记业务数据，绝不写密钥。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Mapping

from .logkit import TaskLogger

__all__ = [
    "DEFAULT_KEEP_DAYS",
    "TextLogger",
    "log_round",
    "new_round_id",
    "open_round_logger",
    "plan_brief",
    "purge_old",
    "write_run_detail",
]

DEFAULT_KEEP_DAYS = 30
# 落盘的视觉事实最多这么多字（够回查配件/无法确认两段，又不把 runs/*.json 撑爆）。
MAX_FACTS_CHARS = 600
_TIME_FMT = "%Y-%m-%d %H:%M:%S"
_ROUND_FMT = "%Y%m%d-%H%M%S"
_LEVEL_TAGS = {"debug": "DEBUG", "info": "INFO ", "warning": "WARN ", "error": "ERROR"}
# debug 级（如「已判定 X → 一级」进度行）不进文件：收尾的判定块已经包含了同样信息。
_SKIP_LEVELS = frozenset({"debug"})
_DECISIONS = {
    "reused": "复用已有",
    "propose_lower_level": "建议新建",
    "needs_review": "待复核",
    "unclassified": "未分类",
    "duplicate": "与表内重复",
}


def new_round_id() -> str:
    """本轮标识，形如 `20261219-213000`。"""
    return time.strftime(_ROUND_FMT)


def _fields_text(fields: Mapping[str, Any]) -> str:
    """把附加字段拼成 `k=v k2=v2`（空字段返回空串）。"""
    parts = [f"{key}={fields[key]}" for key in sorted(fields)]
    return (" | " + " ".join(parts)) if parts else ""


class TextLogger:
    """把日志写成可读文本行（`时间 | 级别 | 内容 | k=v`），可选同时打到控制台。

    Attributes:
        path: 日志文件路径。
        round_id: 本轮标识（首行会写一轮开始标记）。
        mirror: 同时转发给它的控制台日志器；None 表示只写文件。
    """

    def __init__(
        self, path: Path, round_id: str, *, mirror: TaskLogger | None = None
    ) -> None:
        """初始化。

        Args:
            path: 日志输出路径。
            round_id: 本轮标识。
            mirror: 需要同步打到控制台的日志器。
        """
        self.path = path
        self.round_id = round_id
        self.mirror = mirror
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _emit(self, level: str, message: str, fields: Mapping[str, Any]) -> None:
        """写一条日志（写失败不影响主流程），并可选转发控制台。"""
        if level in _SKIP_LEVELS:
            return
        stamp = time.strftime(_TIME_FMT)
        tag = _LEVEL_TAGS.get(level, level.upper())
        head, _, rest = str(message).partition("\n")
        text = f"{stamp} | {tag} | {head}{_fields_text(fields)}"
        if rest:
            text = f"{text}\n{rest}"
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except OSError:
            pass
        if self.mirror is not None:
            getattr(self.mirror, level)(message, **fields)

    def debug(self, message: str, **fields: Any) -> None:
        """写 debug 级别日志。"""
        self._emit("debug", message, fields)

    def info(self, message: str, **fields: Any) -> None:
        """写 info 级别日志。"""
        self._emit("info", message, fields)

    def warning(self, message: str, **fields: Any) -> None:
        """写 warning 级别日志。"""
        self._emit("warning", message, fields)

    def error(self, message: str, **fields: Any) -> None:
        """写 error 级别日志。"""
        self._emit("error", message, fields)


def open_round_logger(
    log_dir: Path, round_id: str, *, mirror: TaskLogger | None = None
) -> TextLogger:
    """按天分文件打开本轮日志：`<log_dir>/run_YYYY-MM-DD.log`。

    Args:
        log_dir: 日志目录。
        round_id: 本轮标识（其前 8 位是日期）。
        mirror: 需要同步打到控制台的日志器。

    Returns:
        文本日志器。
    """
    day = round_id[:8]
    name = f"run_{day[:4]}-{day[4:6]}-{day[6:8]}.log" if len(day) == 8 else "run.log"
    return TextLogger(log_dir / name, round_id, mirror=mirror)


def write_run_detail(runs_dir: Path, round_id: str, payload: Mapping[str, Any]) -> Path:
    """把这一轮的完整明细写到 `<runs_dir>/<round_id>.json`。

    Args:
        runs_dir: 明细目录。
        round_id: 本轮标识。
        payload: 要落盘的明细（判定清单、未处理、群消息等）。

    Returns:
        写出的文件路径。
    """
    runs_dir.mkdir(parents=True, exist_ok=True)
    path = runs_dir / f"{round_id}.json"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return path


def plan_brief(plan: Any) -> dict[str, Any]:
    """一条判定的落盘摘要（日志与 `runs/<round>.json` 共用）。

    `facts`（视觉事实）与 `claimed_bundle`（模型原始配件）也落盘，
    否则「G 少了配件」时无法回答是视觉没写还是模型漏列（2026-12-21）。
    """
    return {
        "product": plan.draft.product_name,
        "decision": plan.decision.value,
        "category": plan.category.label() if plan.category else "",
        "source": plan.category_source.value,
        "bundle": plan.bundle_text,
        "claimed_bundle": list(getattr(plan, "claimed_bundle", ())),
        "facts": (getattr(plan, "image_facts_text", "") or "")[:MAX_FACTS_CHARS],
        "warnings": list(plan.warnings),
        "reason": plan.reason,
    }


def _plan_block(plan: Any) -> str:
    """一条判定的多行可读文本（标题行 + 固定方案/告警/理由）。"""
    brief = plan_brief(plan)
    label = _DECISIONS.get(brief["decision"], brief["decision"])
    lines = [f"{brief['product']} → {brief['category'] or '（无建议）'}（{label}）"]
    lines.append(f"    固定方案：{brief['bundle'] or '（无）'}")
    for warning in brief["warnings"]:
        lines.append(f"    告警：{warning}")
    if brief["reason"]:
        lines.append(f"    理由：{brief['reason']}")
    return "\n".join(lines)


def log_round(
    logger: TaskLogger,
    plans: Any,
    unprocessed: Any,
    failed: Mapping[str, str],
) -> None:
    """把本轮每个产品的判定、未处理与缺表原因逐条写进日志（可读多行）。"""
    for plan in plans:
        logger.info(_plan_block(plan))
    for item in unprocessed:
        logger.warning(
            f"未处理：{item.product_name}（阶段 {item.stage}）{item.reason}"
        )
    for name, why in failed.items():
        logger.warning(f"无法给建议：{name}（{why}）")


def purge_old(
    log_dir: Path, runs_dir: Path, *, days: int = DEFAULT_KEEP_DAYS
) -> int:
    """删掉超过保留天数的日志与明细。

    Args:
        log_dir: 日志目录。
        runs_dir: 明细目录。
        days: 保留天数。

    Returns:
        删除的文件个数。
    """
    cutoff = time.time() - days * 86400
    removed = 0
    for folder in (log_dir, runs_dir):
        if not folder.is_dir():
            continue
        for item in folder.iterdir():
            if not item.is_file():
                continue
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink()
                    removed += 1
            except OSError:
                continue
    return removed
