"""群成员与名单（值对象 + 聚合）。

设计要点：
- **代码内零人名**：名单**每天 17:00 刷新一次** —— `remind` 强制刷新并落 `_work/roster.json`，
  其余任务只读缓存（缓存缺失时兜底拉一次）；要临时刷新用 `--refresh-roster`；
- **不做人员类型映射**：谁是什么类型只读源表 `C 列`；
- 群昵称常带装饰：班组前缀（`开发助理A班-黎如诗`）与**尾部状态括号**（`吴香珠（休息）`），
  统一用 `short_name_of` 归一后比对。
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

CLASS_PREFIX_SEPARATOR = "-"
ZERO_WIDTH = ("\u200b", "\ufeff")
TRAILING_BRACKETS = re.compile(
    r"\s*[（(【\[「〖『〔]([^）)】\]」〗』〕]*)[）)】\]」〗』〕]\s*$"
)
"""**尾部**状态括号段：`（休息）`、`(请假)`、`【外勤】`、`「休假」`、`〖休假〗`、
`（11.3-11.4休假）`（可多层，循环剥）。"""
LEFT_BRACKET = re.compile(r"[（(【\[「〖『〔]")
"""任意左括号（用于“括号写得不配对”时的兜底截断）。"""


def _candidates(text: str) -> list[str]:
    """昵称按 `-` 切出的候选姓名段。

    顺序即匹配优先级：**末段 → 首段 → 中间段**。
    末段优先是为了保持旧格式（`部门-姓名`）的行为不变。

    Args:
        text: 已剥掉尾部括号的昵称。

    Returns:
        去空白后的候选段（单段时原样返回）。
    """
    parts = [part.strip() for part in text.split(CLASS_PREFIX_SEPARATOR) if part.strip()]
    if len(parts) <= 1:
        return parts
    return [parts[-1], parts[0], *parts[1:-1]]


def short_name_of(nickname: str, known: Collection[str] = ()) -> str:
    """取群昵称里的姓名部分。

    按固定顺序剥两类装饰：

    1. **尾部括号段**：`吴香珠（休息）` → `吴香珠`（可多层，反复剥干净；整名就是括号时不剥）；
       支持 `（）` `()` `【】` `[]` `「」` `〖〗` `『』` `〔〕` 八种括号；
       - 幂等兜底：括号**没写配对**时（如 `吴香珠（休假）11.3-11.4）`）→ 截断到第一个左括号之前；
    2. **班组前缀/后缀**：`人事部A班-吴香珠` → `吴香珠`。

    Args:
        nickname: 群昵称原文。
        known: 已知姓名池（通常是源表里出现过的人名）。给了就**优先取能命中的那一段**——
            于是 `开发助理B班-徐鑫玲`（部门在前）与 `徐鑫玲-开发助理B班`（姓名在前）
            都能得到 `徐鑫玲`，不依赖同事统一书写顺序。

    Returns:
        归一化后的姓名；无装饰时原样返回。
    """
    text = (nickname or "").strip()
    for char in ZERO_WIDTH:
        text = text.replace(char, "")
    while TRAILING_BRACKETS.search(text):
        candidate = TRAILING_BRACKETS.sub("", text)
        if not candidate:  # 整个昵称就是括号内容 → 不剥，避免变成空名
            break
        text = candidate
    if known:  # 有锚：哪一段是源表里的真人名就用哪一段（兼容两种书写顺序）
        for candidate in _candidates(text):
            if candidate in known:
                return candidate
    # 括号手误没配对（多一个 `）` / 少一个 `（`）时的兜底：截断到第一个左括号之前
    head = LEFT_BRACKET.split(text, maxsplit=1)[0].strip()
    if head:  # 前半段为空就不动（如整名就是「（休息）」）
        text = head
    if CLASS_PREFIX_SEPARATOR in text:
        text = text.rsplit(CLASS_PREFIX_SEPARATOR, 1)[-1].strip()
    return text


class Member(BaseModel):
    """一名群成员（值对象）。

    Attributes:
        nickname: 群昵称原文。
        short_name: 去班组前缀后的姓名（与源表人名比对用）。
        open_id: 飞书 `ou_...`，`@` 人时必须。
    """

    model_config = ConfigDict(frozen=True)

    nickname: str
    short_name: str
    open_id: str


class Roster(BaseModel):
    """本次运行解析出的名单（聚合）。

    Attributes:
        members: 开发部群全部成员。
        non_fillers: 不参与点名的姓名（来自 `.env` 的 `RUN_NON_FILLERS`）。
        reporters: 通报接收人姓名（来自 `.env` 的 `RUN_REPORTERS`）。
        fetched_on: 群成员拉取日期（自然日缓存用）；None 表示无缓存。
        known_names: 历次见过的群成员名（跨天累积，只增不减）——用于区分“新入职首日”与“改名”。
    """

    members: list[Member] = Field(default_factory=list)
    non_fillers: frozenset[str] = frozenset()
    reporters: frozenset[str] = frozenset()
    fetched_on: date | None = None
    known_names: frozenset[str] = frozenset()

    def is_fresh(self, today: date) -> bool:
        """这批名单是否今天拉的（**仅诊断用**，不参与刷新决策）。

        Args:
            today: 当前日期。

        Returns:
            缓存来自今天返回 True；无缓存或已过期返回 False。

        Note:
            刷新决策在 services 层：`remind`（17:00）无条件刷新，其余任务只读缓存。
        """
        return self.fetched_on is not None and self.fetched_on == today

    def remember(self) -> Roster:
        """把本次成员并入 `known_names`（供缓存落盘，跨天记住“见过的名字”）。

        Returns:
            新实例；`known_names` 已合并本次成员的短名。
        """
        names = self.known_names | {m.short_name for m in self.members}
        return self.model_copy(update={"known_names": names})

    def is_first_seen(self, name: str) -> bool:
        """该名字是否第一次见到（区分“新入职首日”与“改名”的关键判据）。

        Args:
            name: 群昵称原文或短名。

        Returns:
            此前从未见过返回 True。
        """
        return short_name_of(name) not in self.known_names

    @property
    def fillers(self) -> list[Member]:
        """需要填表的人（群成员去掉 `non_fillers`）。

        `.env` 里既可写姓名，也可写 `ou_...`（`open_id`）—— 后者不受改名影响，
        也是同名不同人时唯一能区分的口径。

        Returns:
            填表人列表。
        """
        return [
            m
            for m in self.members
            if m.short_name not in self.non_fillers and m.open_id not in self.non_fillers
        ]

    @property
    def reporter_members(self) -> list[Member]:
        """通报接收人对应的成员（用于 `@`）。

        同样兼容 `RUN_REPORTERS` 写姓名或 `ou_...`。

        Returns:
            命中的成员列表；`.env` 里的人不在群内时会被跳过。
        """
        return [
            m
            for m in self.members
            if m.short_name in self.reporters or m.open_id in self.reporters
        ]

    def resolve(self, known: Iterable[str]) -> Roster:
        """用已知姓名池（源表人名）校正成员短名。

        昵称写法不统一时（`部门-姓名` / `姓名-部门`）纯靠位置取会取错，
        这里改为“哪一段能在源表里找到真人名就用哪一段”。

        Args:
            known: 源表里出现过的人名集合。

        Returns:
            校正后的新实例；`known` 为空时原样返回。
        """
        pool = frozenset(known)
        if not pool:
            return self
        members = [
            member.model_copy(update={"short_name": short_name_of(member.nickname, pool)})
            for member in self.members
        ]
        return self.model_copy(update={"members": members})

    def find(self, name: str) -> Member | None:
        """按姓名（源表写法或短名）查成员。

        Args:
            name: 姓名。

        Returns:
            命中的成员；未命中返回 None。
        """
        target = short_name_of(name)
        return next((m for m in self.members if m.short_name == target), None)

    def missing_in_group(self, persons: Iterable[str]) -> list[str]:
        """找出源表中出现、但群里找不到的姓名。

        Args:
            persons: 源表人员名集合。

        Returns:
            姓名列表；可能是离职、也可能只是改了昵称（需人工核）。
        """
        known = {m.short_name for m in self.members}
        return sorted({short_name_of(p) for p in persons if short_name_of(p) not in known})
