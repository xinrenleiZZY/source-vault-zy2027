"""消息发送安全阀 + 样式分流。

铁律（设计方案 §6.2）：
- 发送前把**最终内容**落 `_work/evidence/`，便于事后核对；
- `RUN_DRY_RUN=true` 时只记录计划，**绝不真的发**。

样式分流（设计方案 §13.2）：
- `style` 有值 → 用 `services/cards.py` 造卡片发 `msg_type=interactive`；
- `style` 为空（默认）→ 走原有纯文本路径。

**两条路径对外方法签名完全一致**，所以业务层（remind / check / missing / weekly）不用感知样式；
“用不用卡片”由组合根 `bootstrap.py` 决定（那里读 `RUN_MESSAGE_STYLE`）。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from clients import MessageClient
from config import EVIDENCE_DIR, MESSAGE_AT_TOKEN, NOTIFY_ATTEMPTS, Settings
from exceptions import MessageSendError

from .cards import (
    AT_SEPARATOR,
    MAX_CARD_BYTES,
    CardStyle,
    build_card,
    build_card_blocks,
    card_mentions,
    card_size,
    link_line,
    linkify_subject,
    sheet_url,
)

LINK_MODE_INLINE = "inline"
"""链接方式：表名内嵌成链接（`remind` / `missing`），**不**再附链接行。"""
LINK_MODE_LINE = "line"
"""链接方式：正文末尾单独一行链接（`check` / `weekly`）。"""
EVIDENCE_KIND_CARD = "card"
EVIDENCE_KIND_TEXT = "text"


def _dump(payload: dict[str, Any]) -> str:
    """把待发内容落盘。

    Args:
        payload: 可序列化内容。

    Returns:
        落盘文件路径。
    """
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = EVIDENCE_DIR / f"message_{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def _kind(card: dict[str, Any] | None) -> str:
    """消息形态名（日志用）：有卡片就是卡片，否则纯文本。"""
    return "卡片" if card else "文本"


class Notifier:
    """统一的消息出口（带 DRY_RUN、证据留存、卡片/文本分流）。"""

    def __init__(
        self,
        chat_id: str,
        messages: MessageClient,
        settings: Settings,
        logger: logging.Logger,
        *,
        style: CardStyle | None = None,
        link_mode: str = LINK_MODE_LINE,
        link_summary: bool = False,
    ) -> None:
        """初始化。

        Args:
            chat_id: `oc_...` 群 ID。
            messages: 飞书消息客户端。
            settings: 运行配置（含 `run_dry_run` 与表格 token / 页签 id）。
            logger: 日志器。
            style: 该任务的卡片外观；**为空则走纯文本**。
            link_mode: `inline`（表名内嵌链接）/ `line`（文末链接行）。
            link_summary: 链接指向汇总表（True）还是源表（False）。
        """
        self.chat_id = chat_id
        self._messages = messages
        self._settings = settings
        self._log = logger
        self._style = style
        self._link_mode = link_mode
        self._link_summary = link_summary

    def send(
        self,
        text: str,
        at_open_ids: Sequence[str] = (),
        at_all: bool = False,
        subtitle: str = "",
        style: CardStyle | None = None,
    ) -> bool:
        """发送（或按安全阀只记录）。

        Args:
            text: 文案（可含 `{at}` 占位符）。
            at_open_ids: 需要 @ 的人。
            at_all: 是否 @ 全体成员（`remind` 用）。
            subtitle: 卡片标题副标题（如 `第一周（5-11）`）；纯文本模式忽略。
            style: 覆盖本次的卡片外观（如 `weekly` 失败传红样式）。

        Returns:
            **真的发出去了**返回 True；DRY_RUN 跳过返回 False。
        """
        card = self._build_card(text, at_open_ids, at_all, subtitle, style)
        path = _dump(
            self._evidence(
                {"text": text, "at": list(at_open_ids), "at_all": at_all}, card
            )
        )
        if self._settings.run_dry_run:
            self._log.info(
                "[DRY_RUN] 不发送%s，仅留档（%s）：@all=%s %s | 表格链接：%s",
                _kind(card),
                path,
                at_all,
                text,
                self._sheet_url(),
            )
            return False
        if card:
            return self._deliver(_kind(card), lambda: self._messages.send_card(self.chat_id, card))
        return self._deliver(
            _kind(card),
            lambda: self._messages.send_text(self.chat_id, text, at_open_ids, at_all),
        )

    def send_blocks(
        self,
        blocks: Sequence[tuple[str, str]],
        tail: str = "",
        subtitle: str = "",
        style: CardStyle | None = None,
    ) -> bool:
        """一条消息内逐行 @ 不同人（`check` 用）。

        Args:
            blocks: `[(open_id, 短句)]`，每块一行。
            tail: 共性尾巴（如「请以上人员及时补充。」）；纯文本模式拼成最后一行。
            subtitle: 卡片标题副标题。
            style: 覆盖本次的卡片外观。

        Returns:
            真的发出去了返回 True；DRY_RUN 跳过返回 False。
        """
        card = self._build_card_blocks(blocks, tail, subtitle, style)
        path = _dump(
            self._evidence(
                {
                    "blocks": [{"at": oid, "text": text} for oid, text in blocks],
                    "tail": tail,
                },
                card,
            )
        )
        rows = len(blocks)
        if self._settings.run_dry_run:
            preview = "\n".join([*(text for _, text in blocks), tail]).strip()
            self._log.info(
                "[DRY_RUN] 不发送%s %d 行，仅留档（%s）：\n%s\n表格链接：%s",
                _kind(card),
                rows,
                path,
                preview,
                self._sheet_url(),
            )
            return False
        if card:
            return self._deliver(
                _kind(card), lambda: self._messages.send_card(self.chat_id, card)
            )
        return self._deliver(
            _kind(card),
            lambda: self._messages.send_blocks(self.chat_id, self._with_tail(blocks, tail)),
        )

    def _deliver(self, kind: str, send: Callable[[], str]) -> bool:
        """真正发出消息：失败**重试**，且每次失败都把原因写进日志。

        以前发送失败只抛异常到控制台（stderr），定时任务环境下日志文件里查不到
        原因；这里补上带上下文（形态 / chat_id / 第几次）的 error 日志。

        Args:
            kind: 消息形态名（卡片/文本），仅用于日志。
            send: 实际发送动作，返回飞书 message_id。

        Returns:
            发出去了返回 True。

        Raises:
            MessageSendError: 重试用尽仍失败（日志里已有每次的失败原因）。
        """
        error: MessageSendError | None = None
        for attempt in range(1, NOTIFY_ATTEMPTS + 1):
            try:
                send()
            except MessageSendError as exc:
                error = exc
                self._log.error(
                    "发送%s失败（第 %d/%d 次，chat=%s）：%s",
                    kind,
                    attempt,
                    NOTIFY_ATTEMPTS,
                    self.chat_id,
                    exc,
                )
                continue
            return True
        if error is not None:
            raise error
        return False

    # ── 卡片构造 ──
    def _build_card(
        self,
        text: str,
        at_open_ids: Sequence[str],
        at_all: bool,
        subtitle: str,
        style: CardStyle | None,
    ) -> dict[str, Any] | None:
        """造「一段正文 + 链接」的卡片；`style` 为空时返回 None（走纯文本）。"""
        card_style = style or self._style
        if card_style is None:
            return None
        body = self._body_with_mentions(text, at_open_ids, at_all)
        url = self._sheet_url()
        link = ""
        if self._link_mode == LINK_MODE_INLINE:
            body = linkify_subject(body, url)
        else:
            link = link_line(url, summary=self._link_summary)
        return self._guard(build_card(card_style, body, link=link, subtitle=subtitle))

    def _build_card_blocks(
        self,
        blocks: Sequence[tuple[str, str]],
        tail: str,
        subtitle: str,
        style: CardStyle | None,
    ) -> dict[str, Any] | None:
        """造「逐行 @ + 尾巴 + 链接行」的卡片；`style` 为空时返回 None。"""
        card_style = style or self._style
        if card_style is None:
            return None
        return self._guard(
            build_card_blocks(
                card_style,
                blocks,
                tail=tail,
                link=link_line(self._sheet_url(), summary=self._link_summary),
                subtitle=subtitle,
            )
        )

    def _body_with_mentions(
        self, text: str, at_open_ids: Sequence[str], at_all: bool
    ) -> str:
        """复刻文本路径的 @ 位置规则（`{at}` 原位替换 / 否则拼最前），但用**卡片语法**。"""
        mentions = card_mentions(at_open_ids, at_all)
        if MESSAGE_AT_TOKEN in text:
            return text.replace(MESSAGE_AT_TOKEN, mentions)
        if mentions:
            return mentions + AT_SEPARATOR + text
        return text

    def _sheet_url(self) -> str:
        """本任务要附的表格链接（源表或汇总表）。"""
        sheet_id = (
            self._settings.feishu_sheet_id_summary
            if self._link_summary
            else self._settings.feishu_sheet_id_daily
        )
        return sheet_url(
            self._settings.feishu_spreadsheet_token,
            sheet_id,
            self._settings.feishu_sheet_url_prefix,
        )

    def _guard(self, card: dict[str, Any]) -> dict[str, Any] | None:
        """卡片超长则降级纯文本（宁可少排版，不能丢消息）。"""
        size = card_size(card)
        if size <= MAX_CARD_BYTES:
            return card
        self._log.warning("卡片 %d 字节超上限 %d，降级为纯文本发送", size, MAX_CARD_BYTES)
        return None

    def _evidence(
        self, payload: dict[str, Any], card: dict[str, Any] | None
    ) -> dict[str, Any]:
        """组装 evidence：保留 `text` / `blocks` 原字段（人可读、断言可用），另存卡片。"""
        kind = EVIDENCE_KIND_CARD if card else EVIDENCE_KIND_TEXT
        evidence: dict[str, Any] = {"chat_id": self.chat_id, "kind": kind, "style": kind}
        evidence.update(payload)
        if card:
            evidence["card"] = card
        return evidence

    @staticmethod
    def _with_tail(
        blocks: Sequence[tuple[str, str]], tail: str
    ) -> list[tuple[str, str]]:
        """纯文本模式下把共性尾巴拼成最后一行（空 open_id = 不 @ 人）。"""
        return [*blocks, ("", tail)] if tail else list(blocks)
