"""名单服务：群成员获取 + 缓存 + 例外名单合并。

刷新规则（设计方案 §2.1）：
- `remind`（17:00）**无条件刷新**；
- 其余任务**只读缓存**（不判断日期）；
- 缓存缺失 / 损坏 → 兜底拉一次；
- `--refresh-roster` 手工强制刷新。
"""

from __future__ import annotations

import logging
from datetime import date

from clients import ChatClient
from config import ROSTER_CACHE, Settings
from exceptions import RosterError
from models import Roster
from pydantic import BaseModel, Field, ValidationError


class RosterCache(BaseModel):
    """`_work/roster.json` 的落盘结构。

    Attributes:
        chat_id: 锁定的开发部群 ID（避免每轮重复查群列表）。
        roster: 名单本体。
    """

    chat_id: str = ""
    roster: Roster = Field(default_factory=Roster)


class RosterService:
    """名单加载（带缓存）。

    Attributes:
        chat_id: 目标群 ID；加载后会填好，供消息服务使用。
    """

    def __init__(self, chat: ChatClient, settings: Settings, logger: logging.Logger) -> None:
        self._chat = chat
        self._settings = settings
        self._log = logger
        self.chat_id = settings.feishu_chat_id

    def load(self, *, refresh: bool = False) -> Roster:
        """取得本次要用的名单。

        Args:
            refresh: True 时无论缓存如何都重新拉群成员。

        Returns:
            已合并例外名单的 `Roster`。
        """
        cached = self._read_cache()
        if cached.chat_id and not self.chat_id:
            self.chat_id = cached.chat_id
        if refresh or not cached.roster.members:
            reason = "强制刷新" if refresh else "无可用缓存"
            self._log.info("刷新群成员（%s）", reason)
            roster = self._fetch(cached.roster)
        else:
            self._log.info("复用群成员缓存（拉取于 %s）", cached.roster.fetched_on)
            roster = cached.roster
        return self._save(roster)

    # ── 内部 ──
    def _fetch(self, previous: Roster) -> Roster:
        """拉群成员并记录"见过的名字"。"""
        if not self.chat_id:
            self.chat_id = self._chat.resolve_chat_id(self._settings.feishu_chat_id)
        members = self._chat.members(self.chat_id)
        roster = Roster(
            members=members,
            fetched_on=date.today(),
            known_names=previous.known_names,
        )
        return roster.remember()

    def _save(self, roster: Roster) -> Roster:
        """补上例外名单并落盘。"""
        merged = roster.model_copy(
            update={
                "non_fillers": self._settings.non_fillers,
                "reporters": self._settings.reporters,
            }
        )
        ROSTER_CACHE.parent.mkdir(parents=True, exist_ok=True)
        ROSTER_CACHE.write_text(
            RosterCache(chat_id=self.chat_id, roster=merged).model_dump_json(indent=2),
            encoding="utf-8",
        )
        return merged

    def _read_cache(self) -> RosterCache:
        """读缓存；缺失或损坏都当作「没有缓存」。"""
        if not ROSTER_CACHE.exists():
            return RosterCache()
        try:
            return RosterCache.model_validate_json(ROSTER_CACHE.read_text(encoding="utf-8"))
        except (ValidationError, ValueError, OSError) as exc:
            self._log.warning("群成员缓存不可用，将重新拉取：%s", exc)
            return RosterCache()

    def require_reporters(self, roster: Roster) -> list[str]:
        """给出通报接收人的 open_id（`.env` 里的人不在群内时明确报错）。

        Args:
            roster: 已加载的名单。

        Returns:
            open_id 列表。

        Raises:
            RosterError: 一个接收人都没匹配上。
        """
        open_ids = [member.open_id for member in roster.reporter_members]
        if not open_ids:
            names = "、".join(sorted(self._settings.reporters)) or "（未配置）"
            raise RosterError(f"通报接收人 {names} 不在群里，请检查 RUN_REPORTERS")
        return open_ids
