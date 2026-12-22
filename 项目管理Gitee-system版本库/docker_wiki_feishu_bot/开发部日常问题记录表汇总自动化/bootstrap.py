"""组合根：**唯一**创建客户端与服务、装配依赖的地方。

依赖方向：`main → bootstrap → services → clients → models`，`utils` 任意层可用。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Final

from clients import ChatClient, FeishuClient, MessageClient, SheetClient
from config import LOG_DIR, MESSAGE_STYLE_CARD, Settings, load_settings
from models import Roster, TaskName
from services.cards import TASK_STYLES
from services.check_service import CheckService
from services.missing_service import MissingService
from services.normalize_service import Normalizer
from services.notify import LINK_MODE_INLINE, LINK_MODE_LINE, Notifier
from services.records import RecordService
from services.remind_service import RemindService
from services.roster_service import RosterService
from services.summary_service import SummaryService
from services.weekly_notify import WeeklyNotifier
from utils import setup_logger

REFRESH_TASKS = (TaskName.REMIND,)
"""默认强制刷新群成员的任务（17:00 那次）。"""

TASK_LINKS: Final[dict[str, tuple[str, bool]]] = {
    TaskName.REMIND.value: (LINK_MODE_INLINE, False),
    TaskName.CHECK.value: (LINK_MODE_LINE, False),
    TaskName.MISSING.value: (LINK_MODE_INLINE, False),
    TaskName.WEEKLY.value: (LINK_MODE_LINE, True),
}
"""任务 → `(链接方式, 是否指向汇总表)`（设计方案 §13.3）。

- `remind` / `missing`：表名内嵌成链接，不另附链接行；
- `check`：文末一行链接（它逐行都含表名，内嵌会变成 N 行重复链接）；
- `weekly`：文末链接行且指向**汇总表**（正文里的表名是记录表，内嵌会指错页签）。
"""


@dataclass
class Runtime:
    """一次运行所需的全部依赖。

    Attributes:
        settings: 运行配置。
        logger: 已配置的日志器。
        sheets: 表格客户端。
        records: 源表读取服务。
        roster: 本次要用的名单。
        roster_service: 名单服务（供通报接收人解析、缓存落盘）。
        messages: 飞书消息客户端（`Notifier` 按任务构造，见 `build_notifier`）。
    """

    settings: Settings
    logger: logging.Logger
    sheets: SheetClient
    records: RecordService
    roster: Roster
    roster_service: RosterService
    messages: MessageClient


def bootstrap(task: TaskName, *, refresh_roster: bool = False) -> Runtime:
    """装配本次运行的依赖。

    Args:
        task: 子命令名（决定是否刷新群成员）。
        refresh_roster: 命令行 `--refresh-roster` 强制刷新。

    Returns:
        装配好的 `Runtime`。

    Raises:
        RuntimeError: 配置缺失（如 `.env` 没有 App Secret）。
    """
    settings = load_settings()
    logger = setup_logger(task.value, LOG_DIR, task.value, settings.run_log_level)

    base = FeishuClient(
        settings.feishu_app_id,
        settings.require_secret(),
        logger,
        timeout=settings.http_timeout,
        attempts=settings.http_retry_attempts,
        wait_min=settings.http_retry_wait_min,
        wait_max=settings.http_retry_wait_max,
        token_margin=settings.token_refresh_margin,
    )
    chat = ChatClient(base, logger, settings.run_group_hint)
    sheets = SheetClient(base, settings.feishu_spreadsheet_token, logger)
    messages = MessageClient(base, logger)

    roster_service = RosterService(chat, settings, logger)
    refresh = refresh_roster or task in REFRESH_TASKS
    roster = roster_service.load(refresh=refresh)
    records = RecordService(
        sheets, settings.feishu_sheet_id_daily, settings.daily_scan_rows, logger
    )
    return Runtime(
        settings=settings,
        logger=logger,
        sheets=sheets,
        records=records,
        roster=roster,
        roster_service=roster_service,
        messages=messages,
    )


def build_notifier(task: TaskName, runtime: Runtime) -> Notifier:
    """按任务装配消息出口。

    卡片或纯文本由 `.env` 的 `RUN_MESSAGE_STYLE` 决定：不是 `card` 时 `style=None`，
    `Notifier` 便走**原有纯文本路径**（保证不改配置时线上行为不变）。

    Args:
        task: 子命令名。
        runtime: 装配好的运行时（提供群 ID、消息客户端、配置、日志器）。

    Returns:
        消息出口。
    """
    link_mode, link_summary = TASK_LINKS[task.value]
    style = (
        TASK_STYLES[task.value]
        if runtime.settings.run_message_style == MESSAGE_STYLE_CARD
        else None
    )
    return Notifier(
        runtime.roster_service.chat_id,
        runtime.messages,
        runtime.settings,
        runtime.logger,
        style=style,
        link_mode=link_mode,
        link_summary=link_summary,
    )


def build_service(task: TaskName, runtime: Runtime) -> object:
    """按子命令创建对应服务。

    Args:
        task: 子命令名。
        runtime: 装配好的运行时。

    Returns:
        具备 `run(today)` 的服务实例。
    """
    settings, logger, roster = (runtime.settings, runtime.logger, runtime.roster)
    notifier = build_notifier(task, runtime)
    if task is TaskName.REMIND:
        return RemindService(notifier, settings, logger)
    if task is TaskName.CHECK:
        return CheckService(runtime.records, roster, notifier, settings, logger)
    if task is TaskName.MISSING:
        normalizer = Normalizer(
            runtime.sheets, settings.feishu_sheet_id_daily, settings, logger
        )
        return MissingService(
            runtime.records,
            roster,
            runtime.roster_service,
            notifier,
            normalizer,
            settings,
            logger,
        )
    return SummaryService(
        runtime.sheets,
        runtime.records,
        settings,
        logger,
        WeeklyNotifier(notifier, roster, runtime.roster_service, logger),
    )
