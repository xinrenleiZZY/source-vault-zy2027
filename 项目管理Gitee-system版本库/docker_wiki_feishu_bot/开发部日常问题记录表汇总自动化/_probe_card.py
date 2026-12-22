"""卡片消息实测：确认飞书 `interactive` 卡片里的 @ 提及是否生效。

⚠️ 会**真的发消息**（往 `.env` 的 `FEISHU_CHAT_ID` 群发 1 张卡片 + 1 条文本对照），
   但**不写表**，也**不改动 4 个任务的任何代码** —— 纯诊断脚本。

用法：
    python _probe_card.py              # 卡片 + 文本对照，各发 1 条
    python _probe_card.py --only card  # 只发卡片
    python _probe_card.py --dry        # 只打印将发送的 JSON，不发

判读方法（看群里那两条消息）：
    ① 卡片第 1 行若渲染成蓝色「@所有人」→ 卡片 @全体**可用**；
    ② 卡片第 2 行若渲染成蓝色「@某人」→ 卡片 @个人**可用**；
    若是原样显示 at 标签源码 → 该写法在卡片里**不生效**，需要换方案。
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Final

from clients.feishu import FeishuClient
from config import LOG_DIR, ROSTER_CACHE, Settings, load_settings
from exceptions import FeishuError
from utils import configure_console, setup_logger, write_stdout

MESSAGES_PATH: Final[str] = "/im/v1/messages"
CARD_AT_ALL: Final[str] = "<at id=all></at>"
CARD_AT_PERSON: Final[str] = "<at id={open_id}></at>"
TEXT_AT_ALL: Final[str] = '<at user_id="all"></at>'
SHEET_URL: Final[str] = "https://feishu.cn/sheets/{token}?sheet={sheet}"
DEMO_NAME: Final[str] = "孙玥"
TASK_NAME: Final[str] = "probe_card"


def load_demo_person() -> tuple[str, str]:
    """从名单缓存取一个用来演示 @ 的人（优先 `孙玥`）。

    Returns:
        `(open_id, 姓名)`；取不到时为空串。
    """
    if not ROSTER_CACHE.exists():
        return "", ""
    data = json.loads(ROSTER_CACHE.read_text(encoding="utf-8"))
    members = data.get("roster", {}).get("members", [])
    for member in members:
        if member.get("short_name") == DEMO_NAME:
            return str(member.get("open_id", "")), DEMO_NAME
    if members:
        return str(members[0].get("open_id", "")), str(members[0].get("short_name", ""))
    return "", ""


def build_card(open_id: str, name: str, settings: Settings) -> dict[str, Any]:
    """构造实测卡片（card v1 JSON）。

    Args:
        open_id: 演示 @个人 用的 `ou_...`；空串时该行只作说明。
        name: 演示对象姓名。
        settings: 运行配置（取表格 token 拼按钮链接）。

    Returns:
        卡片 JSON（尚未序列化）。
    """
    person = CARD_AT_PERSON.format(open_id=open_id) if open_id else "（名单缓存里没人）"
    judge = (
        "**判读**：① 显示成蓝色「@所有人」= 卡片 @全体可用；"
        f"② 显示成蓝色「@{name}」= 卡片 @个人可用；"
        "若原样显示成 at 标签源码 = 卡片不认这种写法。"
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "blue",
            "title": {"tag": "plain_text", "content": "【联调】卡片 @ 提及实测（可忽略）"},
        },
        "elements": [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**① @全体（卡片写法）**：{CARD_AT_ALL}",
                },
            },
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**② @个人（卡片写法）**：{person}（{name}）",
                },
            },
            {"tag": "hr"},
            {"tag": "div", "text": {"tag": "lark_md", "content": judge}},
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "type": "primary",
                        "text": {"tag": "plain_text", "content": "按钮测试：打开问题汇总表"},
                        "url": SHEET_URL.format(
                            token=settings.feishu_spreadsheet_token,
                            sheet=settings.feishu_sheet_id_summary,
                        ),
                    }
                ],
            },
        ],
    }


def build_payloads(
    chat_id: str, card: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """组装卡片与文本对照两条消息体。"""
    return {
        "card": {
            "receive_id": chat_id,
            "msg_type": "interactive",
            "content": json.dumps(card, ensure_ascii=False),
        },
        "text": {
            "receive_id": chat_id,
            "msg_type": "text",
            "content": json.dumps(
                {"text": f"{TEXT_AT_ALL}【对照】文本消息的 @全体（正在用的写法）"},
                ensure_ascii=False,
            ),
        },
    }


def send(client: FeishuClient, payload: dict[str, Any], tag: str) -> str:
    """发送一条，失败不抛（诊断脚本继续跑另一条）。"""
    try:
        data = client.post(MESSAGES_PATH, payload, {"receive_id_type": "chat_id"})
    except FeishuError as exc:
        client.logger.error("[%s] 发送失败：%s", tag, exc, exc_info=True)
        return ""
    return str(data.get("message_id", ""))


def main() -> int:
    """入口。

    Returns:
        `0` 成功；`1` 发送失败；`2` 配置缺失。
    """
    parser = argparse.ArgumentParser(description="飞书卡片 @ 提及实测")
    parser.add_argument(
        "--only", choices=("card", "text", "both"), default="both", help="只发某一条"
    )
    parser.add_argument("--dry", action="store_true", help="只打印 JSON，不发送")
    args = parser.parse_args()

    configure_console()
    settings = load_settings()
    logger = setup_logger(TASK_NAME, LOG_DIR, TASK_NAME, settings.run_log_level)
    if not settings.feishu_chat_id:
        logger.error("`.env` 里没有 FEISHU_CHAT_ID，无法发送")
        return 2

    open_id, name = load_demo_person()
    payloads = build_payloads(
        settings.feishu_chat_id, build_card(open_id, name, settings)
    )
    logger.info("目标群 %s（来自 .env）", settings.feishu_chat_id)
    logger.info(
        "卡片 JSON %d 字节（上限 30KB）", len(payloads["card"]["content"].encode("utf-8"))
    )
    if args.dry:
        write_stdout(json.dumps(payloads, ensure_ascii=False, indent=2))
        return 0

    try:
        client = FeishuClient(
            settings.feishu_app_id,
            settings.require_secret(),
            logger,
            timeout=settings.http_timeout,
            attempts=settings.http_retry_attempts,
            wait_min=settings.http_retry_wait_min,
            wait_max=settings.http_retry_wait_max,
            token_margin=settings.token_refresh_margin,
        )
    except RuntimeError as exc:
        logger.error("%s", exc)
        return 2

    tags = ("card", "text") if args.only == "both" else (args.only,)
    results = {tag: send(client, payloads[tag], tag) for tag in tags}
    failed = [tag for tag, mid in results.items() if not mid]
    for tag, mid in results.items():
        logger.info("[%s] message_id=%s", tag, mid or "(失败)")
    write_stdout(
        json.dumps(
            {
                "chat_id": settings.feishu_chat_id,
                "demo_person": f"{name} {open_id}",
                "sent": results,
                "verdict": "请回群里看：卡片里两条提及是否渲染成蓝色 @，对照文本那条是否 @所有人 生效",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
