"""飞书「消息侧」适配层（公共包 `feishu_msg_common`）。

只做两件事：拿项目自己的 app 凭证造 `FeishuApi`、把「发群 / 私聊 / 群成员」包成
业务能直接用的方法。表格读写、多维表格 `records/search`、单元格图片仍走
`automation_portal_common` —— 公共包没有这些能力。

坑（本项目的既定口径，别改）：
- 凭证必须显式传参：配置来自 `.env` / `<work>/settings.json` / 平台环境变量，
  `settings.json` 里的值不在 `os.environ`，公共包按 `env_path` 读会读不到。
- `Notifier` 默认 `dry_run=True`，且每次发送都会往 outbox 落 JSON → `outbox_dir=None`，
  真发时才显式传 `dry_run=False`。
- 群成员不用公共包的 `Directory.load_chat`（要通讯录权限，且它不保留姓名）；
  直接翻 `/im/v1/chats/{id}/members` 拿 `name` + `member_id`。
"""

from __future__ import annotations

from typing import Any

from feishu_msg_common import FeishuApi, FeishuApiError, Notifier

__all__ = ["FeishuMessenger", "build_api", "chat_members"]

# 发送失败一律不炸业务：网络错 / 令牌失败 / 令牌失效 / 参数非法。
_SEND_ERRORS = (FeishuApiError, OSError, RuntimeError, ValueError)
_MEMBERS_PATH = "/im/v1/chats/%s/members"
_PAGE_SIZE = 100


def build_api(app_id: str, app_secret: str) -> FeishuApi:
    """按项目配置造公共包的 `FeishuApi`（内含令牌缓存与 429/5xx 重试）。

    Args:
        app_id: 飞书应用 App ID。
        app_secret: 飞书应用 App Secret。

    Returns:
        `FeishuApi` 实例。
    """
    return FeishuApi(app_id=app_id, app_secret=app_secret)


def chat_members(api: FeishuApi, chat_id: str, *, logger: Any = None) -> dict[str, str]:
    """拉群成员：`{群昵称: open_id}`（拉不到返回空字典，不抛）。

    Args:
        api: 公共包 `FeishuApi`。
        chat_id: 群 id；空串直接返回空字典。
        logger: 日志器；None 时不记。

    Returns:
        姓名 → open_id（同名只留第一条）。
    """
    room = (chat_id or "").strip()
    if not room:
        return {}
    try:
        items = api.page(
            _MEMBERS_PATH % room,
            params={"member_id_type": "open_id"},
            page_size=_PAGE_SIZE,
        )
    except _SEND_ERRORS as exc:
        if logger is not None:
            logger.warning(f"拉群成员失败，本次不 @ 人：{exc}")
        return {}
    members: dict[str, str] = {}
    for item in items:
        name = str(item.get("name") or "").strip()
        open_id = str(item.get("member_id") or "").strip()
        if name and open_id:
            members.setdefault(name, open_id)
    return members


class FeishuMessenger:
    """文本消息出口：发群 / 私聊（试算不真发，失败只记日志返回空串）。"""

    def __init__(self, api: FeishuApi, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: 公共包 `FeishuApi`。
            logger: 日志器；None 时不记。
        """
        self._api = api
        self._notifier = Notifier(api, dry_run=True, outbox_dir=None)
        self._log = logger

    def send_chat(self, chat_id: str, text: str, *, preview: bool = False) -> str:
        """发群文本。

        Args:
            chat_id: 群 id（`oc_…`）；空串表示不发。
            text: 消息正文（可含 `<at user_id="ou_…"></at>`）。
            preview: True = 试算，不真发。

        Returns:
            飞书 message_id；没发（未配 / 空文本 / 试算 / 失败）返回空串。
        """
        return self._send((chat_id or "").strip(), text, preview)

    def send_dm(self, open_id: str, text: str, *, preview: bool = False) -> str:
        """按 open_id 发私聊文本（同 `send_chat` 的空值与试算口径）。

        Args:
            open_id: 接收人 open_id；空串表示不发。
            text: 消息正文。
            preview: True = 试算，不真发。

        Returns:
            飞书 message_id；没发返回空串。
        """
        target = (open_id or "").strip()
        return self._send(f"open:{target}" if target else "", text, preview)

    def _send(self, target: str, text: str, preview: bool) -> str:
        """公共发送流程：空值/试算直接返回，异常吞成日志。

        Args:
            target: 公共包的 target（`oc_…` 或 `open:ou_…`）。
            text: 消息正文。
            preview: True = 试算，不真发。

        Returns:
            飞书 message_id 或空串。
        """
        body = (text or "").strip()
        if not target or not body or preview:
            return ""
        try:
            res = self._notifier.send_text(target, body, dry_run=False)
        except _SEND_ERRORS as exc:
            if self._log is not None:
                self._log.error(f"飞书消息发送失败：{exc}")
            return ""
        return str(res.get("message_id") or "")
