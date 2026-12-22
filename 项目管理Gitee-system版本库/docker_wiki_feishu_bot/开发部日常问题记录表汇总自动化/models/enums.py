"""领域枚举。

注意：`RoleType` 是**业务枚举**（汇总表的人员类型行），不是人员映射 ——
谁属于哪一类一律以源表 `C 列` 为准，代码内不维护人名。
"""

from __future__ import annotations

from enum import Enum


class RoleType(str, Enum):
    """人员类型（源表 C 列取值）。"""

    DEV = "开发"
    DESIGN = "设计"
    PROBATION_ASSISTANT = "转正助理"
    NEW_ASSISTANT = "新人助理"


class ModuleType(str, Enum):
    """问题模块（汇总表模块列取值，当前 8 类；以线上表头为准）。"""

    PRODUCT = "产品相关"
    COLLAB = "沟通协作"
    PROCESS = "流程执行"
    HS_CODE = "HS编码"
    PURCHASE = "采购/下单"
    DESIGN = "设计相关"
    DOCS = "资料/文档"
    OTHER = "其他"


class YesNo(str, Enum):
    """「是否需周汇总」取值。"""

    YES = "是"
    NO = "否"
    BLANK = ""


class IssueKind(str, Enum):
    """填写问题的类型（一人只报一条，优先级：BAD_DATE > INCOMPLETE > NOT_RECORDED）。"""

    NOT_RECORDED = "not_recorded"
    """完全没有记录。"""

    INCOMPLETE = "incomplete"
    """有记录但必填字段不全。"""

    BAD_DATE = "bad_date"
    """有记录但日期写错、无法识别（需本人修正）。"""


class TaskName(str, Enum):
    """CLI 子命令 / 定时任务名。"""

    REMIND = "remind"
    CHECK = "check"
    MISSING = "missing"
    WEEKLY = "weekly"


class RunStatus(str, Enum):
    """一次运行的结果状态。"""

    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"


class SkipReason(str, Enum):
    """跳过原因（写入日志与结构化响应）。"""

    REST_DAY = "目标日为休息日（周日），静默跳过"
    NOT_MONDAY = "非周一，跳过周汇总"
    NO_FILLER = "名单为空，跳过"
    NO_DATA = "统计区间内无符合条件的数据，跳过"
    DRY_RUN = "DRY_RUN 开启，仅记录计划不执行"
