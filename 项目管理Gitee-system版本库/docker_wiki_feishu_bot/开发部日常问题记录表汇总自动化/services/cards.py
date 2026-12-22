"""卡片构造（纯函数：零 IO、零外部依赖，可完全脱网单测）。

卡片里的 @ 语法与纯文本消息**不同**（2026-10-16 真机实测）：
- @个人：`<at id=ou_xxx></at>`；文本消息是 `<at user_id="ou_xxx"></at>`
- @全体：`<at id=all></at>`

混用会**静默失效**（消息照发，但没人被 @ 到），所以这里的常量与
`clients/feishu/message.py` 的文本模板刻意分开，并用单测守住。
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from config import MSG_SUBJECT, SHEET_URL_PREFIX_DEFAULT

CARD_AT_ALL: Final[str] = "<at id=all></at>"
CARD_AT_TEMPLATE: Final[str] = "<at id={open_id}></at>"
AT_SEPARATOR: Final[str] = " "
"""@ 与正文之间的空格：飞书不会自动补，不加会粘成「@何敏未填写」。"""

MAX_CARD_BYTES: Final[int] = 25_000
"""卡片序列化上限（官方 30KB，保守取 25KB）；超限由 `Notifier` 降级发纯文本。"""

SHEET_URL: Final[str] = "{prefix}/{token}?sheet={sheet}"
"""表格链接模板；`prefix` 必须与 token 类型匹配（`/sheets` 直链 / `/wiki` 知识库）。"""
LINK_DAILY: Final[str] = "打开记录表：{url}"
LINK_SUMMARY: Final[str] = "打开问题汇总表：{url}"
TITLE_SEPARATOR: Final[str] = " · "
SUBJECT_PATTERN: Final[re.Pattern[str]] = re.compile(rf"《?{re.escape(MSG_SUBJECT)}》?")
"""匹配表名（含可选书名号），用于把表名换成链接。"""


@dataclass(frozen=True, slots=True)
class CardStyle:
    """卡片外观。

    Attributes:
        title: 标题主文案。
        color: 飞书 header 配色（blue / orange / yellow / green / red）。
    """

    title: str
    color: str


STYLE_REMIND: Final[CardStyle] = CardStyle("开发部日常问题记录表 · 填写提醒", "blue")
STYLE_CHECK: Final[CardStyle] = CardStyle("开发部日常问题记录表填写检查", "orange")
STYLE_MISSING: Final[CardStyle] = CardStyle("未填通报", "yellow")
STYLE_WEEKLY_DONE: Final[CardStyle] = CardStyle("周汇总完成", "green")
STYLE_WEEKLY_FAILED: Final[CardStyle] = CardStyle("周汇总失败", "red")
TASK_STYLES: Final[dict[str, CardStyle]] = {
    "remind": STYLE_REMIND,
    "check": STYLE_CHECK,
    "missing": STYLE_MISSING,
    "weekly": STYLE_WEEKLY_DONE,
}
"""任务 → 默认外观（`weekly` 失败时由调用方显式传 `STYLE_WEEKLY_FAILED`）。"""


def card_at_person(open_id: str) -> str:
    """单个 @ 人的标签。"""
    return CARD_AT_TEMPLATE.format(open_id=open_id)


def card_mentions(open_ids: Sequence[str], at_all: bool = False) -> str:
    """@ 标签串（@全体排在具体 @ 之前）。"""
    mentions = "".join(card_at_person(open_id) for open_id in open_ids)
    return CARD_AT_ALL + mentions if at_all else mentions


def block_line(open_id: str, text: str) -> str:
    """逐行 @ 的一行；`open_id` 为空则只放文案（兜底行不 @ 人）。"""
    if not open_id:
        return text
    return card_at_person(open_id) + AT_SEPARATOR + text


def sheet_url(token: str, sheet_id: str, prefix: str = SHEET_URL_PREFIX_DEFAULT) -> str:
    """表格页签链接（源表 / 汇总表同一套拼法）。

    Args:
        token: 表格 token（`/sheets/` 直链 token 或 `/wiki/` 节点 token）。
        sheet_id: 页签 ID。
        prefix: 链接前缀（含文档类型路径），默认为普通电子表格直链。

    Returns:
        可直接打开的链接；前缀与 token 类型不匹配时飞书会报页面不存在。
    """
    return SHEET_URL.format(prefix=prefix.rstrip("/"), token=token, sheet=sheet_id)


def link_line(url: str, *, summary: bool = False) -> str:
    """文末那行链接（裸 URL，飞书会自动识别成可点链接）。"""
    return (LINK_SUMMARY if summary else LINK_DAILY).format(url=url)


def linkify_subject(text: str, url: str) -> str:
    """把正文里的表名换成 markdown 链接（保留原本的书名号）。

    Args:
        text: 含表名的正文。
        url: 表名指向的链接。

    Returns:
        表名处已换成 `[《开发部日常问题记录表》](url)` 的正文。
    """
    return SUBJECT_PATTERN.sub(lambda match: f"[{match.group(0)}]({url})", text)


def build_title(style: CardStyle, subtitle: str = "") -> str:
    """标题 = 主文案（+ 副标题），用 ` · ` 连接。"""
    return f"{style.title}{TITLE_SEPARATOR}{subtitle}" if subtitle else style.title


def check_subtitle(count: int, day: date | None = None) -> str:
    """`check` 的副标题（口径：有问题的**人数**，不是问题条数）。

    Args:
        count: 有问题的**人数**。
        day: 本次检查的目标日；给了就在人数前带上 `MM-DD`。

    Returns:
        形如 `10-16 · 3 人需处理`（不传日期时 `3 人需处理`）。
    """
    head = f"{day:%m-%d} · " if day else ""
    return f"{head}{count} 人需处理"


def build_card(
    style: CardStyle, body: str, link: str = "", subtitle: str = ""
) -> dict[str, Any]:
    """「一段正文 + 可选文末链接行」的卡片（remind / missing / weekly 用）。

    Args:
        style: 标题与配色。
        body: 正文（可含 `@` 标签）。
        link: 文末链接行文案；空串则不加。
        subtitle: 标题副标题。

    Returns:
        卡片 JSON。
    """
    elements = [_div(body)]
    if link:
        elements += [{"tag": "hr"}, _div(link)]
    return _card(style, build_title(style, subtitle), elements)


def build_card_blocks(
    style: CardStyle,
    blocks: Sequence[tuple[str, str]],
    tail: str = "",
    link: str = "",
    subtitle: str = "",
) -> dict[str, Any]:
    """「逐行 @ 不同人（+ 可选共性尾巴）+ 可选链接行」的卡片（check 用）。

    Args:
        style: 标题与配色。
        blocks: `[(open_id, 短句)]`，每块一行。
        tail: 共性尾巴（如「请以上人员及时补充。」）。
        link: 文末链接行文案。
        subtitle: 标题副标题。

    Returns:
        卡片 JSON。
    """
    elements = [_div(block_line(open_id, text)) for open_id, text in blocks]
    if tail:
        elements.append(_div(tail))
    if link:
        elements += [{"tag": "hr"}, _div(link)]
    return _card(style, build_title(style, subtitle), elements)


def card_size(card: dict[str, Any]) -> int:
    """卡片序列化后的字节数（长度守卫用）。"""
    return len(json.dumps(card, ensure_ascii=False).encode("utf-8"))


def _div(content: str) -> dict[str, Any]:
    """一个 markdown 文本块。"""
    return {"tag": "div", "text": {"tag": "lark_md", "content": content}}


def _card(style: CardStyle, title: str, elements: list[dict[str, Any]]) -> dict[str, Any]:
    """组装卡片壳（config / header / elements）。"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": style.color,
            "title": {"tag": "plain_text", "content": title},
        },
        "elements": elements,
    }


__all__ = [
    "AT_SEPARATOR",
    "CARD_AT_ALL",
    "CARD_AT_TEMPLATE",
    "MAX_CARD_BYTES",
    "STYLE_CHECK",
    "STYLE_MISSING",
    "STYLE_REMIND",
    "STYLE_WEEKLY_DONE",
    "STYLE_WEEKLY_FAILED",
    "TASK_STYLES",
    "CardStyle",
    "block_line",
    "build_card",
    "build_card_blocks",
    "build_title",
    "card_at_person",
    "card_mentions",
    "card_size",
    "check_subtitle",
    "link_line",
    "linkify_subject",
    "sheet_url",
]
