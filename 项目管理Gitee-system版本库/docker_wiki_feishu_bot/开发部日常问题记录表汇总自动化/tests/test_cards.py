"""卡片构造与样式分流（脱网）。

守住的几条红线：
- 卡片里的 @ 必须是 `<at id=...>`，**绝不能**出现文本消息的 `<at user_id=...>`（混用会静默失效）；
- 表名内嵌链接要保留书名号，不能出现双书名号；
- 纯文本模式的尾巴拼成最后一行、且不 @ 人；
- 卡片超长必须降级成纯文本，不丢消息。
"""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from config import NOTIFY_ATTEMPTS, Settings
from exceptions import MessageSendError
from services.notify import LINK_MODE_INLINE, LINK_MODE_LINE, Notifier

from services import cards, notify

SUBJECT = "开发部日常问题记录表"
OPEN_A = "ou_aaaa"
OPEN_B = "ou_bbbb"


@pytest.fixture(autouse=True)
def evidence_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """让 evidence 落到临时目录。

    core 的 `EVIDENCE_DIR` 是模块级常量、`notify` 已按值导入，所以要打在 `notify` 上。

    Args:
        tmp_path: pytest 临时目录。
        monkeypatch: 打桩工具。

    Returns:
        evidence 目录。
    """
    target = tmp_path / "evidence"
    monkeypatch.setattr(notify, "EVIDENCE_DIR", target)
    return target


class _FakeMessages:
    """替身：只记录调用，不碰网络。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def send_text(
        self, chat_id: str, text: str, at_open_ids: tuple[str, ...] = (), at_all: bool = False
    ) -> str:
        self.calls.append(("text", {"text": text, "at": list(at_open_ids), "at_all": at_all}))
        return "m_text"

    def send_blocks(self, chat_id: str, blocks: list[tuple[str, str]]) -> str:
        self.calls.append(("blocks", list(blocks)))
        return "m_blocks"

    def send_card(self, chat_id: str, card: dict[str, Any]) -> str:
        self.calls.append(("card", card))
        return "m_card"


class _FailingMessages(_FakeMessages):
    """替身：每次发送都失败（用来验证重试与错误日志）。"""

    def send_card(self, chat_id: str, card: dict[str, Any]) -> str:
        self.calls.append(("card", card))
        raise MessageSendError("飞书返回 code=99991663 msg=bot not in chat")

    def send_text(
        self, chat_id: str, text: str, at_open_ids: tuple[str, ...] = (), at_all: bool = False
    ) -> str:
        self.calls.append(("text", {"text": text}))
        raise MessageSendError("飞书返回 code=99991663 msg=bot not in chat")


def _notifier(style: cards.CardStyle | None = None, **kwargs: Any) -> tuple[Notifier, _FakeMessages]:
    """造一个走替身消息客户端的 Notifier。"""
    fake = _FakeMessages()
    settings = Settings(run_dry_run=False)
    notifier = Notifier(
        "oc_x", fake, settings, logging.getLogger("test"), style=style, **kwargs
    )
    return notifier, fake


def _card_of(fake: _FakeMessages) -> dict[str, Any]:
    """取第一次调用发出去的卡片（并断言走的是卡片）。"""
    kind, payload = fake.calls[0]
    assert kind == "card"
    return payload


def _text_of(fake: _FakeMessages) -> dict[str, Any]:
    """取第一次调用发出去的文本（并断言走的是纯文本）。"""
    kind, payload = fake.calls[0]
    assert kind == "text"
    return payload


# ── @ 语法 ──
def test_mentions_use_card_syntax() -> None:
    assert cards.card_mentions([OPEN_A]) == f"<at id={OPEN_A}></at>"
    assert cards.card_mentions([OPEN_A], at_all=True) == (
        f"<at id=all></at><at id={OPEN_A}></at>"
    )


def test_block_line_prefixes_mention_with_space() -> None:
    assert cards.block_line(OPEN_A, "未填写") == f"<at id={OPEN_A}></at> 未填写"


def test_block_line_without_open_id_has_no_mention() -> None:
    """兜底行（无 open_id）只放文案，不 @ 人。"""
    assert cards.block_line("", "未填写") == "未填写"


# ── 链接 ──
def test_linkify_subject_keeps_book_marks() -> None:
    url = "https://example.com/sheet"
    assert cards.linkify_subject(f"《{SUBJECT}》", url) == f"[《{SUBJECT}》]({url})"
    assert cards.linkify_subject(f"A {SUBJECT} B", url) == f"A [{SUBJECT}]({url}) B"


def test_linkify_subject_never_doubles_book_marks() -> None:
    linked = cards.linkify_subject(f"《{SUBJECT}》", "https://x")
    assert "《[" not in linked
    assert "]》" not in linked


def test_link_line_targets_summary_sheet_when_asked() -> None:
    assert cards.link_line("https://x") == "打开记录表：https://x"
    assert cards.link_line("https://x", summary=True) == "打开问题汇总表：https://x"


# ── 卡片结构 ──
def test_remind_card_inlines_subject_and_has_no_link_row() -> None:
    notifier, fake = _notifier(cards.STYLE_REMIND, link_mode=LINK_MODE_INLINE)
    notifier.send(f"请填写《{SUBJECT}》。", at_all=True)

    card = _card_of(fake)
    assert card["header"]["template"] == "blue"
    assert len(card["elements"]) == 1  # 只有正文：没有 hr、没有链接行
    body = card["elements"][0]["text"]["content"]
    assert body.startswith('<at id=all></at> ')
    prefix = Settings(run_dry_run=False).feishu_sheet_url_prefix
    assert f"[《{SUBJECT}》]({prefix}/" in body


def test_check_card_has_rows_tail_and_link_row() -> None:
    notifier, fake = _notifier(cards.STYLE_CHECK, link_mode=LINK_MODE_LINE)
    notifier.send_blocks(
        [(OPEN_A, "未填写"), (OPEN_B, "「问题描述」未填完整")],
        tail="请以上人员及时补充。",
        subtitle=cards.check_subtitle(2),
    )

    card = _card_of(fake)
    assert card["header"]["template"] == "orange"
    assert card["header"]["title"]["content"] == "开发部日常问题记录表填写检查 · 2 人需处理"
    elements = card["elements"]
    assert len(elements) == 5  # 2 行 + 尾巴 + hr + 链接行
    assert elements[0]["text"]["content"] == f"<at id={OPEN_A}></at> 未填写"
    assert elements[1]["text"]["content"] == f"<at id={OPEN_B}></at> 「问题描述」未填完整"
    assert elements[2]["text"]["content"] == "请以上人员及时补充。"
    assert elements[3] == {"tag": "hr"}
    assert elements[4]["text"]["content"].startswith("打开记录表：https://")


def test_check_subtitle_puts_date_in_front() -> None:
    assert cards.check_subtitle(3) == "3 人需处理"
    assert cards.check_subtitle(3, date(2026, 10, 16)) == "10-16 · 3 人需处理"


def test_weekly_link_points_to_summary_sheet() -> None:
    """`weekly` 的链接指向汇总表页签。"""
    settings = Settings(run_dry_run=False)
    notifier, fake = _notifier(cards.STYLE_WEEKLY_DONE, link_summary=True)
    notifier.send("正文", [OPEN_B], subtitle="第一周（5-11）")

    card = _card_of(fake)
    assert card["header"]["title"]["content"] == "周汇总完成 · 第一周（5-11）"
    link = card["elements"][-1]["text"]["content"]
    assert link == (
        f"打开问题汇总表：{settings.feishu_sheet_url_prefix}"
        f"/{settings.feishu_spreadsheet_token}"
        f"?sheet={settings.feishu_sheet_id_summary}"
    )


def test_sheet_url_follows_configured_prefix() -> None:
    """wiki 节点 token 必须用 `/wiki` 前缀，否则飞书报「页面不存在」。"""
    prefix = "https://acn2rcrjqm27.feishu.cn/wiki/"
    assert cards.sheet_url("NODE", "0QiyKI", prefix) == (
        "https://acn2rcrjqm27.feishu.cn/wiki/NODE?sheet=0QiyKI"
    )
    assert cards.sheet_url("NODE", "0QiyKI") == (
        f"{cards.SHEET_URL_PREFIX_DEFAULT}/NODE?sheet=0QiyKI"
    )


def test_dry_run_log_contains_sheet_link(caplog: pytest.LogCaptureFixture) -> None:
    """干跑留档日志要带上表格链接，方便核对链接有没有拼错。"""
    settings = Settings(run_dry_run=True)
    fake = _FakeMessages()
    notifier = Notifier(
        "oc_x",
        fake,
        settings,
        logging.getLogger("test"),
        style=cards.STYLE_CHECK,
        link_mode=LINK_MODE_LINE,
    )
    with caplog.at_level(logging.INFO, logger="test"):
        notifier.send_blocks([(OPEN_A, "未填写")], tail="请以上人员及时补充。")
        notifier.send("正文")

    assert fake.calls == []  # 干跑不真发
    expected = cards.sheet_url(
        settings.feishu_spreadsheet_token,
        settings.feishu_sheet_id_daily,
        settings.feishu_sheet_url_prefix,
    )
    assert expected in caplog.text


def test_send_failure_retries_and_logs_reason(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """发送失败要重试，并把原因写进日志（以前只在控制台 stderr，日志文件查不到）。"""
    notifier = Notifier(
        "oc_x",
        _FailingMessages(),
        Settings(run_dry_run=False),
        logging.getLogger("test"),
        style=cards.STYLE_CHECK,
        link_mode=LINK_MODE_LINE,
    )
    with caplog.at_level(logging.ERROR, logger="test"), pytest.raises(MessageSendError):
        notifier.send("正文")

    assert caplog.text.count("发送卡片失败") == NOTIFY_ATTEMPTS  # 重试用尽
    assert "99991663" in caplog.text  # 带飞书错误码
    assert "oc_x" in caplog.text  # 带群 ID


def test_style_override_wins() -> None:
    """`weekly` 失败时用红样式覆盖默认的绿样式。"""
    notifier, fake = _notifier(cards.STYLE_WEEKLY_DONE)
    notifier.send("正文", [OPEN_B], style=cards.STYLE_WEEKLY_FAILED)
    assert _card_of(fake)["header"]["template"] == "red"


def test_card_never_uses_text_mention_syntax() -> None:
    """红线：卡片里混入文本消息的 `<at user_id=...>` 会静默失效。"""
    notifier, fake = _notifier(cards.STYLE_CHECK)
    notifier.send_blocks([(OPEN_A, "未填写")], tail="尾巴", subtitle=cards.check_subtitle(1))

    blob = json.dumps(_card_of(fake), ensure_ascii=False)
    assert "<at user_id=" not in blob
    assert f"<at id={OPEN_A}></at>" in blob


# ── 纯文本模式（style 为空）──
def test_no_style_sends_plain_text() -> None:
    notifier, fake = _notifier()
    notifier.send("正文", [OPEN_A], at_all=True)
    assert _text_of(fake) == {"text": "正文", "at": [OPEN_A], "at_all": True}


def test_no_style_appends_tail_as_last_block() -> None:
    notifier, fake = _notifier()
    notifier.send_blocks([(OPEN_A, "未填写")], tail="尾巴")
    kind, blocks = fake.calls[0]
    assert kind == "blocks"
    assert blocks == [(OPEN_A, "未填写"), ("", "尾巴")]


# ── 降级 ──
def test_oversize_card_falls_back_to_text() -> None:
    notifier, fake = _notifier(cards.STYLE_REMIND)
    huge = "X" * (cards.MAX_CARD_BYTES + 1000)
    notifier.send(huge)
    assert _text_of(fake)["text"] == huge


# ── evidence ──
def test_evidence_keeps_text_and_card(evidence_in_tmp: Path) -> None:
    notifier, _ = _notifier(cards.STYLE_REMIND, link_mode=LINK_MODE_INLINE)
    notifier.send(f"请填写《{SUBJECT}》。")

    path = next(evidence_in_tmp.glob("message_*.json"))
    evidence = json.loads(path.read_text(encoding="utf-8"))
    assert evidence["kind"] == "card"
    assert evidence["style"] == "card"
    assert evidence["text"] == f"请填写《{SUBJECT}》。"  # 原字段保留
    assert evidence["card"]["header"]["template"] == "blue"
