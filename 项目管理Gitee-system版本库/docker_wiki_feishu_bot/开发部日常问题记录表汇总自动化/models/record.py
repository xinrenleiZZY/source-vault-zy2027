"""源表记录（值对象）。"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict

from .enums import YesNo

# 六项必填字段的对外名称：报错与提醒文案里直接用这几个字
FIELD_DAY = "日期"
FIELD_PERSON = "人员"
FIELD_ROLE = "人员类型"
FIELD_MODULE = "问题模块"
FIELD_BRIEF = "当天问题简述"
FIELD_WEEKLY = "是否需周汇总"

NONE_TEXT = "无"
"""当天没问题时，简述列应填的字（此时问题模块/是否需周汇总可为空）。"""


class DailyRecord(BaseModel):
    """源表《日常问题记录》的一行。

    Attributes:
        row_no: 源表行号（1 基，报错时用于定位）。
        raw_day: 日期原文（可能是 `2026-10-10` 或 `2026/10/7`）。
        day: 解析后的日期；无法解析为 None。
        person: 人员（源表写法）。
        role: 人员类型原文。
        module: 问题模块原文。
        brief: 当天问题简述原文。
        source: 问题来源/发现人。
        handling: 当天处理情况。
        need_weekly: 是否需周汇总原文。
    """

    model_config = ConfigDict(frozen=True)

    row_no: int
    raw_day: str = ""
    day: date | None = None
    person: str = ""
    role: str = ""
    module: str = ""
    brief: str = ""
    source: str = ""
    handling: str = ""
    need_weekly: str = ""

    def missing_fields(self) -> list[str]:
        """返回缺失的必填字段名（按需求给出的字段顺序）。

        Returns:
            缺失字段的中文名列表；完整时为空列表。

        Note:
            唯一豁免：`当天问题简述 = 无` 时，`问题模块` 与 `是否需周汇总` 允许为空。
        """
        exempt = self.brief == NONE_TEXT
        missing: list[str] = []
        if self.day is None:
            missing.append(FIELD_DAY)
        if not self.person:
            missing.append(FIELD_PERSON)
        if not self.role:
            missing.append(FIELD_ROLE)
        if not self.module and not exempt:
            missing.append(FIELD_MODULE)
        if not self.brief:
            missing.append(FIELD_BRIEF)
        if not self.need_weekly and not exempt:
            missing.append(FIELD_WEEKLY)
        return missing

    @property
    def has_bad_day(self) -> bool:
        """日期格子写了东西但无法识别。

        Returns:
            有原文但解析失败返回 True。
        """
        return bool(self.raw_day) and self.day is None

    @property
    def is_complete(self) -> bool:
        """六项必填是否齐全。

        Returns:
            齐全返回 True。
        """
        return not self.missing_fields()

    @property
    def needs_weekly(self) -> bool:
        """是否参与周汇总（`H 列 = 是`）。

        Returns:
            需要周汇总返回 True。
        """
        return self.need_weekly == YesNo.YES.value
