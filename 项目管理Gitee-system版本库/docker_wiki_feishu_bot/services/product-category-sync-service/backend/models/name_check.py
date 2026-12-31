"""新品分配表品名检查的领域模型（值对象 + 实体）。纯数据，不依赖网络/文件。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "AssignRecord",
    "CheckOutcome",
    "LeafCategory",
    "NameIssue",
    "SummaryOutcome",
]


class LeafCategory(BaseModel):
    """产品分类表的一条末级类目（值对象）。

    Attributes:
        levels: 一/二/三级类目原文（没填的层为空串）。
        text: 末级类目 = `levels` 里最后一个非空值。
        row_no: 来源行号（1 基，排障用）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    levels: tuple[str, str, str] = ("", "", "")
    text: str = Field(min_length=1)
    row_no: int = Field(ge=1)


class AssignRecord(BaseModel):
    """新品分配表的一条记录（实体）。

    Attributes:
        record_id: 多维表格 record_id。
        index: 记录序号（视图顺序，1 基）；小于起始序号的不检查。
        product_name: 新品品名原文（已去首尾空白）。
        developer: 开发人员（@ 谁用）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str = Field(min_length=1)
    index: int = Field(ge=1)
    product_name: str = ""
    developer: str = ""


class NameIssue(BaseModel):
    """一条不合格的品名（实体）。

    Attributes:
        record_id: 多维表格 record_id。
        index: 记录序号（1 基）。
        product_name: 品名原文。
        developer: 开发人员。
        reason: 不合格原因（如「品名未包含产品分类表任一末级类目」）。
        first_seen_at: 当天首次发现时间（`YYYY-MM-DD HH:MM:SS`，汇总用）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str = Field(min_length=1)
    index: int = Field(ge=1)
    product_name: str = Field(min_length=1)
    developer: str = ""
    reason: str = ""
    first_seen_at: str = ""


class CheckOutcome(BaseModel):
    """一轮小时检查的结果。

    Attributes:
        checked: 本轮真正检查的品名条数（空品名、序号不够的跳过）。
        issues: 本轮发现的问题。
        notified: 群消息是否发出。
        silent: 没有问题（静默退出）。
        dry_run: 试算（不外发）。
        message: 发出的群消息正文。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    checked: int = 0
    issues: tuple[NameIssue, ...] = ()
    notified: bool = False
    silent: bool = False
    dry_run: bool = False
    message: str = ""


class SummaryOutcome(BaseModel):
    """17:40 汇总私聊的结果。

    Attributes:
        day: 汇总日期 `YYYY-MM-DD`。
        issues: 当天累计的问题清单。
        dm_notified: 私聊是否发出。
        silent: 当天没有问题（不发）。
        dry_run: 试算（不外发）。
        message: 发出的汇总正文。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    day: str = ""
    issues: tuple[NameIssue, ...] = ()
    dm_notified: bool = False
    silent: bool = False
    dry_run: bool = False
    message: str = ""
