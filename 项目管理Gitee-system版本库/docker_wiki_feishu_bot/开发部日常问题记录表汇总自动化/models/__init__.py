"""领域层：纯 Pydantic 模型，零外部依赖。

对外只暴露本 `__all__`；上层（services / clients / handlers）一律从这里导入。
"""

from .common import BaseResponse
from .enums import (
    IssueKind,
    ModuleType,
    RoleType,
    RunStatus,
    SkipReason,
    TaskName,
    YesNo,
)
from .record import (
    FIELD_BRIEF,
    FIELD_DAY,
    FIELD_MODULE,
    FIELD_PERSON,
    FIELD_ROLE,
    FIELD_WEEKLY,
    NONE_TEXT,
    DailyRecord,
)
from .roster import Member, Roster, short_name_of
from .summary import (
    ColumnPlan,
    PeriodKey,
    RoleSummary,
    SheetMeta,
    SummaryPlan,
    cn_week,
    column_letter,
)
from .validation import FillIssue, MissingReport

__all__ = [
    # enums
    "IssueKind",
    "ModuleType",
    "RoleType",
    "RunStatus",
    "SkipReason",
    "TaskName",
    "YesNo",
    # common
    "BaseResponse",
    # record
    "DailyRecord",
    "FIELD_BRIEF",
    "FIELD_DAY",
    "FIELD_MODULE",
    "FIELD_PERSON",
    "FIELD_ROLE",
    "FIELD_WEEKLY",
    "NONE_TEXT",
    # roster
    "Member",
    "Roster",
    "short_name_of",
    # summary
    "ColumnPlan",
    "PeriodKey",
    "RoleSummary",
    "SheetMeta",
    "SummaryPlan",
    "cn_week",
    "column_letter",
    # validation
    "FillIssue",
    "MissingReport",
]
