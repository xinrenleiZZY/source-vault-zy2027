"""按姓名从飞书群成员列表里找 open_id（群消息里 @ 人用）。

飞书给群成员接口的 `name` 是「群昵称」，业务表里的操作人是姓名，两边不一定
100% 一致；所以匹配顺序是：完全相等 → 归一化后相等 → 唯一包含。找不到就返回
空串（调用方退化成「只写名字不 @」），不抛异常。

拉成员走公共包 `FeishuApi.page`（`feishu_common.chat_members`）：不用公共包的
`Directory`（它反查姓名要通讯录权限，而 `list_chat_members` 只回 open_id 不保留姓名）。
"""

from __future__ import annotations

from typing import Any

from .feishu_common import chat_members
from ..utils.text_normalize import normalize

__all__ = ["ChatMemberDirectory"]


class ChatMemberDirectory:
    """群成员姓名 → open_id 的查询器（结果缓存在实例里，不落全局）。"""

    def __init__(self, api: Any, chat_id: str, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: 公共包 `FeishuApi`（`PortalClients.notify_api`）。
            chat_id: 群 id；空串表示不查。
            logger: 日志器；None 时不记。
        """
        self._api = api
        self._chat_id = (chat_id or "").strip()
        self._log = logger
        self._members: dict[str, str] | None = None

    def open_id(self, name: str) -> str:
        """按姓名查 open_id。

        Args:
            name: 姓名（表里「操作人」列的值）。

        Returns:
            open_id；找不到返回空串。
        """
        target = normalize(name or "")
        if not target:
            return ""
        members = self._load()
        if not members:
            return ""
        for member_name, open_id in members.items():
            if normalize(member_name) == target:
                return open_id
        hits = [
            open_id
            for member_name, open_id in members.items()
            if target in normalize(member_name) or normalize(member_name) in target
        ]
        return hits[0] if len(hits) == 1 else ""

    def _load(self) -> dict[str, str]:
        """拉一次群成员并缓存（失败时缓存空表，不抛）。"""
        if self._members is not None:
            return self._members
        self._members = chat_members(self._api, self._chat_id, logger=self._log)
        return self._members
