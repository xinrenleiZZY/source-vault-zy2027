"""16:00 的审核提醒：分类表里审核状态为空、其余列都填完的行 → 群里 @ 孙玥 + 私聊她一份。

口径（2026-12-22 用户定）：
- 未审核 = `审核状态` 列为空**空串**；`/` 算已填（三级类目 / 分类目理由常写 `/` 表示无）。
- 其余列都要有值；只有 `产品效果图`、`采购对接表模板链接` 允许为空。
- 周一至周六 16:00 跑（调度在插件 `app/timetable.py`）；0 条未审核 → 静默不发。
- 群消息 @ 审核人；同时按 `REVIEW_OPEN_ID` 私聊一份不带 @ 的同款正文（留空则只发群）。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .clients.chat_members import ChatMemberDirectory
from .clients.notifier import ChatNotifier, DirectNotifier
from .clients.portal import build_clients
from .plugin_env import ROOT, read_env, work_root
from .schedule_run import EnvContext
from .utils.logkit import make_logger
from .utils.sheet_cells import cell_text, fill_merges
from .utils.text_normalize import normalize

__all__ = [
    "MAX_LISTED",
    "ReviewOutcome",
    "ReviewPending",
    "build_message",
    "pending_reviews",
    "run_review_reminder",
]

# 群里最多列 5 条，超出写「…等 N 个」。
MAX_LISTED = 5
# 表头第 2 行（grid 0 基索引 1）；第 1 行是同步链接。
_HEADER_ROW = 1
# 这几列允许为空（审核状态列本身另判）。
_OPTIONAL_HEADERS = ("产品效果图", "采购对接表模板链接", "同步ID")
# 展示时当「无」的占位符（判定时 `/` 算已填，只是不写进展示文本）。
_DISPLAY_BLANK = {"", "/", "／", "-", "—", "－"}


@dataclass(frozen=True)
class ReviewPending:
    """一条未审核行。

    Attributes:
        row_no: 表格行号（1 基）。
        product_name: 产品品名。
        category: `一级 > 二级` 的展示文本。
    """

    row_no: int
    product_name: str
    category: str


@dataclass(frozen=True)
class ReviewOutcome:
    """一轮审核提醒的结果。

    Attributes:
        pending: 未审核条数。
        notified: 是否发出群消息。
        dm_notified: 是否发出私聊消息。
        silent: 没有未审核行（静默退出）。
        dry_run: 是否只是预览（未真发）。
        message: 发出的消息正文。
    """

    pending: int = 0
    notified: bool = False
    dm_notified: bool = False
    silent: bool = False
    dry_run: bool = False
    message: str = ""


def _cell(row: Sequence[Any], index: int) -> str:
    """取单元格文本（越界返回空串）。"""
    return cell_text(row[index]).strip() if 0 <= index < len(row) else ""


def _header(grid: Sequence[Sequence[Any]]) -> list[str]:
    """归一化后的表头（第 2 行）。"""
    row = grid[_HEADER_ROW] if len(grid) > _HEADER_ROW else ()
    return [normalize(cell_text(cell)) for cell in row]


def _index_of(header: Sequence[str], prefix: str) -> int:
    """按表头前缀找列索引；找不到返回 -1。

    表头已 `normalize`（会 casefold）→ 前缀也要归一化，否则「同步ID」匹配不上「同步id」。
    """
    want = normalize(prefix)
    return next((i for i, text in enumerate(header) if text.startswith(want)), -1)


def pending_reviews(grid: Sequence[Sequence[Any]]) -> tuple[ReviewPending, ...]:
    """找出未审核行（审核状态为空串，其余列都有值）。

    Args:
        grid: 整张表的二维网格（已 fill 合并单元格）。

    Returns:
        未审核行元组（按行号升序）。
    """
    header = _header(grid)
    review = _index_of(header, "审核状态")
    if review < 0:
        return ()
    excluded = {review}
    for prefix in _OPTIONAL_HEADERS:
        index = _index_of(header, prefix)
        if index >= 0:
            excluded.add(index)
    required = [i for i, text in enumerate(header) if text and i not in excluded]
    product = _index_of(header, "产品品名")
    level1 = _index_of(header, "一级类目")
    level2 = _index_of(header, "二级类目")
    items: list[ReviewPending] = []
    for row_no, row in enumerate(grid[_HEADER_ROW + 1 :], start=_HEADER_ROW + 2):
        if _cell(row, review):
            continue
        if not all(_cell(row, index) for index in required):
            continue
        parts = (_cell(row, level1), _cell(row, level2))
        category = " > ".join(part for part in parts if part not in _DISPLAY_BLANK)
        items.append(ReviewPending(row_no=row_no, product_name=_cell(row, product), category=category))
    return tuple(items)


def build_message(
    items: Sequence[ReviewPending], *, mention: str, link: str = "", max_listed: int = MAX_LISTED
) -> str:
    """拼群消息（最多列 `max_listed` 条，超出写「等 N 个」；空清单返回空串）。

    Args:
        items: 未审核行。
        mention: `@` 文本（open_id 命中为 `<at …>`，否则纯文本 `@姓名`；私聊传空串）。
        link: 分类表链接（空则不附）。
        max_listed: 最多列几条。

    Returns:
        消息正文；没有未审核行返回空串（调用方按「不发」处理）。
    """
    if not items:
        return ""
    lines = [f"【新品产品分类表】有 {len(items)} 个产品待审核："]
    for item in items[:max_listed]:
        suffix = f"（{item.category}）" if item.category else ""
        lines.append(f"· {item.product_name}{suffix}")
    if len(items) > max_listed:
        lines.append(f"…等 {len(items)} 个")
    tail = f"{mention} 请审核" if mention else "请审核"
    lines.append(tail + (f"：{link}" if link else ""))
    return "\n".join(lines)


def _grid(document: Any) -> list[list[Any]]:
    """读第一张表的二维网格并填充合并单元格。"""
    table = document.tables[0]
    grid = [list(row) for row in table.values]
    fill_merges(grid, (table.metadata or {}).get("merges") or [])
    return grid


def _dump(outcome: ReviewOutcome) -> None:
    """把本轮结果写进 `<work>/review_last_run.json`（页面与排障用）。"""
    payload = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pending": outcome.pending,
        "notified": outcome.notified,
        "dm_notified": outcome.dm_notified,
        "silent": outcome.silent,
        "message": outcome.message,
    }
    try:
        path = work_root() / "review_last_run.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        return


def _notify(
    api: Any, ctx: EnvContext, items: Sequence[ReviewPending], *, chat_id: str,
    mention: str, logger: Any, preview: bool,
) -> tuple[str, str, str]:
    """发群消息 + 私聊审核人一份；预览时只拼正文。

    Returns:
        (群消息正文, 群 message_id, 私聊 message_id)；未发送时对应值为空串。
    """
    link = ctx.config("CATEGORY_TABLE_URL")
    message = build_message(items, mention=mention, link=link)
    if preview:
        return message, "", ""
    sent = ChatNotifier(api, chat_id, logger=logger).send(message)
    dm_open = (ctx.config("REVIEW_OPEN_ID") or "").strip()
    dm_text = build_message(items, mention="", link=link)
    dm_sent = DirectNotifier(api, dm_open, logger=logger).send(dm_text)
    return message, sent, dm_sent


def run_review_reminder(
    env_path: Path | None = None, dry_run: bool | None = None
) -> ReviewOutcome:
    """跑一次审核提醒：读表 → 找未审核 → 拼消息 → 发群 + 私聊（0 条就静默）。

    Args:
        env_path: `.env` 路径；None 用项目根的（容器里没有则用环境变量）。
        dry_run: True = 只预览（拼好消息不外发）；None/False = 正常发送。

    Returns:
        本轮结果。
    """
    preview = bool(dry_run)
    logger = make_logger(None, name="review-reminder")
    ctx = EnvContext(read_env(env_path or (ROOT / ".env")))
    clients = build_clients(ctx)
    items = pending_reviews(_grid(clients.reader.read(clients.table_url)))
    if not items:
        logger.info("没有未审核产品，静默退出")
        outcome = ReviewOutcome(silent=True, dry_run=preview)
        _dump(outcome)
        return outcome
    chat_id = ctx.config("ALERT_CHAT_ID")
    reviewer = (ctx.config("REVIEW_MENTION_NAME") or "").strip()
    open_id = ""
    if not preview and reviewer:
        open_id = ChatMemberDirectory(clients.reader.api, chat_id, logger=logger).open_id(reviewer)
    if open_id:
        mention = f'<at user_id="{open_id}"></at>'
    else:
        mention = f"@{reviewer}" if reviewer else ""
    message, sent, dm_sent = _notify(
        clients.reader.api, ctx, items,
        chat_id=chat_id, mention=mention, logger=logger, preview=preview,
    )
    outcome = ReviewOutcome(
        pending=len(items), notified=bool(sent), dm_notified=bool(dm_sent),
        dry_run=preview, message=message,
    )
    logger.info(
        "审核提醒", pending=outcome.pending, notified=outcome.notified,
        dm_notified=outcome.dm_notified, dry_run=preview,
    )
    _dump(outcome)
    return outcome
