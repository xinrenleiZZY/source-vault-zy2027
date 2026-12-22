"""群与群成员接口（ACL：外部 JSON → 领域对象 `Member`）。"""

from __future__ import annotations

import logging

from exceptions import FeishuError, RosterError
from models import Member, short_name_of

from .base import FeishuClient

CHATS_PATH = "/im/v1/chats"


class ChatClient:
    """机器人所在群与群成员。

    Attributes:
        hint: 群名关键词（用于从机器人所在群中锁定目标群）。
    """

    def __init__(self, base: FeishuClient, logger: logging.Logger, hint: str = "") -> None:
        self._base = base
        self._log = logger
        self.hint = hint

    def candidates(self) -> list[tuple[str, str]]:
        """列出机器人所在的全部群。

        Returns:
            `[(chat_id, 群名)]`。
        """
        return [
            (str(item.get("chat_id", "")), str(item.get("name") or ""))
            for item in self._base.page(CHATS_PATH, {"user_id_type": "open_id"})
            if item.get("chat_id")
        ]

    def resolve_chat_id(self, configured: str = "") -> str:
        """确定目标群：优先用配置值，否则按关键词匹配。

        Args:
            configured: `.env` 里配置的 `FEISHU_CHAT_ID`；为空则自动匹配。

        Returns:
            `oc_...` 群 ID。

        Raises:
            RosterError: 一个群都没匹配上（附上候选清单便于排查）。
        """
        if configured:
            return configured
        groups = self.candidates()
        for chat_id, name in groups:
            if self.hint and self.hint in name:
                self._log.info("已锁定群：%s（%s）", name, chat_id)
                return chat_id
        names = "、".join(name or chat_id for chat_id, name in groups) or "（机器人不在任何群）"
        raise RosterError(f"未找到名称含「{self.hint}」的群；候选：{names}")

    def members(self, chat_id: str) -> list[Member]:
        """拉群成员并转成领域对象。

        Args:
            chat_id: 群 ID。

        Returns:
            成员列表（`nickname` 为原文，`short_name` 已去班组前缀）。

        Raises:
            RosterError: 拉取群成员失败。
        """
        try:
            raw = self._base.page(
                f"{CHATS_PATH}/{chat_id}/members", {"member_id_type": "open_id"}
            )
        except FeishuError as exc:
            raise RosterError(f"拉取群成员失败：{exc}") from exc
        members = [
            Member(
                nickname=item.get("name") or "",
                short_name=short_name_of(item.get("name") or ""),
                open_id=str(item.get("member_id", "")),
            )
            for item in raw
            if item.get("member_id")
        ]
        self._log.info("群成员 %d 人", len(members))
        return members
