"""填写检查结果（值对象）。"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from .enums import IssueKind
from .roster import Member


class FillIssue(BaseModel):
    """一个人员的填写问题。

    Attributes:
        name: 姓名（源表写法）。
        kind: 问题类型（优先级：日期无法识别 > 未填全 > 完全未填）。
        missing: 缺失的字段名；仅 `未填全` 时非空。
        raw_day: 日期原文；仅 `日期无法识别` 时非空（用于提醒修正）。
        member: 解析到的群成员（用于 `@`）；未命中时为 None。
    """

    model_config = ConfigDict(frozen=True)

    name: str
    kind: IssueKind
    missing: tuple[str, ...] = ()
    raw_day: str = ""
    member: Member | None = None

    @property
    def is_not_recorded(self) -> bool:
        """是否「完全没有记录」。

        Returns:
            是则为 True。
        """
        return self.kind is IssueKind.NOT_RECORDED

    def bracket_text(self) -> str:
        """给出 `00:00` 文案里括号内的那段。

        Returns:
            `未填全` → `王五缺少：问题模块`；`日期无法识别` → `李四日期无法识别`；`完全未填` → 空串。
        """
        if self.kind is IssueKind.BAD_DATE:
            return f"{self.name}日期无法识别"
        if not self.missing:
            return ""
        return f"{self.name}缺少：{'、'.join(self.missing)}"


class MissingReport(BaseModel):
    """某一天的填写情况汇总（聚合）。

    Attributes:
        day: 目标日。
        issues: 逐人的问题列表。
    """

    day: date
    issues: list[FillIssue] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        """是否无需处理（全部填好）。

        Returns:
            没有问题则为 True。
        """
        return not self.issues

    @property
    def not_recorded(self) -> list[FillIssue]:
        """完全未填的人。

        Returns:
            问题列表。
        """
        return [issue for issue in self.issues if issue.is_not_recorded]

    @property
    def incomplete(self) -> list[FillIssue]:
        """有记录但未填全的人。

        Returns:
            问题列表。
        """
        return [issue for issue in self.issues if issue.kind is IssueKind.INCOMPLETE]

    @property
    def bad_date(self) -> list[FillIssue]:
        """日期无法识别的人。

        Returns:
            问题列表。
        """
        return [issue for issue in self.issues if issue.kind is IssueKind.BAD_DATE]

    @property
    def names(self) -> list[str]:
        """涉及人员的姓名。

        Returns:
            姓名列表（保持 issues 顺序）。
        """
        return [issue.name for issue in self.issues]
