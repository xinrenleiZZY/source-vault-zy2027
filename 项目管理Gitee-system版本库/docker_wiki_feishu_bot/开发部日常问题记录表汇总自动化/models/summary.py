"""周汇总模型（值对象 + 聚合）。

周期口径（见 `services/period.py`）：
取值窗口是**整周（周一~周日）**——调休上班的周日也要能进汇总；
归属月仍按「**周一~周六**内天数更多的月」定（平手归上月；口径不变，避免周序号位移），
再在该月内连续编号（**不跳号**）；文本形如 `第二周（5-11）` / `第一周（11/30-12/6）`。
"""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_CN_DIGITS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六"}


def cn_week(week_no: int) -> str:
    """把周序号转成 `第一周` 这样的中文写法。

    Args:
        week_no: 月内连续周序号（1 基）。

    Returns:
        中文周次；超出 1~6 时退化为 `第N周`。
    """
    return f"第{_CN_DIGITS.get(week_no, week_no)}周"


def column_letter(col_idx: int) -> str:
    """0 基列号 → Excel 列字母。

    Args:
        col_idx: 0 基列号（0 → `A`）。

    Returns:
        列字母。
    """
    letters = ""
    idx = col_idx + 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


class PeriodKey(BaseModel):
    """一个统计周期（值对象）。

    Attributes:
        year: 归属年。
        month: 归属月（1~12）。
        week_no: 月内连续周序号（1 基）。
        start: 取值窗口起始日（周一）。
        end: 取值窗口结束日（周日）。
    """

    model_config = ConfigDict(frozen=True)

    year: int
    month: int
    week_no: int
    start: date
    end: date

    def text(self) -> str:
        """周期单元格文本。

        Returns:
            同月 `第二周（5-10）`；跳月 `第一周（11/30-12/5）`。
        """
        if self.start.month == self.end.month:
            body = f"{self.start.day}-{self.end.day}"
        else:
            body = f"{self.start.month}/{self.start.day}-{self.end.month}/{self.end.day}"
        return f"{cn_week(self.week_no)}（{body}）"

    @property
    def match_key(self) -> tuple[int, int, int]:
        """定位行用的键（与表内周期文本的 `第N周` 对齐）。

        Returns:
            `(年份, 月份, 周序号)`。
        """
        return (self.year, self.month, self.week_no)


class SheetMeta(BaseModel):
    """页签元信息（值对象）。

    Attributes:
        sheet_id: 页签 ID（如 `PTLscI`）。
        title: 页签名（如 `问题汇总表`）。
        row_count: 页签总行数。
        column_count: 页签总列数。
    """

    model_config = ConfigDict(frozen=True)

    sheet_id: str
    title: str
    row_count: int = 0
    column_count: int = 0


class ColumnPlan(BaseModel):
    """汇总表列契约（每次写入前从线上表头读出）。

    Attributes:
        prefix_cols: 年份 / 月份 / 周期 / 人员类型 的 0 基列号。
        module_cols: 模块名 → 0 基列号（顺序即表头顺序）。
        total_col: 「合计」列号。
        detail_col: 「问题明细」列号。
    """

    model_config = ConfigDict(frozen=True)

    prefix_cols: tuple[int, int, int, int]
    module_cols: dict[str, int]
    total_col: int
    detail_col: int


class RoleSummary(BaseModel):
    """某人员类型在一个周期内的汇总（写一行）。

    Attributes:
        period: 周期。
        role: 人员类型（原文字面值）。
        counts: 模块名 → 问题条数（只记非零项）。
        details: 编号 + 换行的明细文本。
    """

    period: PeriodKey
    role: str
    counts: dict[str, int] = Field(default_factory=dict)
    details: str = ""

    @property
    def total(self) -> int:
        """问题合计。

        Returns:
            各模块计数之和。
        """
        return sum(self.counts.values())

    def to_row(self, plan: ColumnPlan) -> list[Any]:
        """按列契约铺成一行单元格值。

        Args:
            plan: 从表头读出的列契约。

        Returns:
            长度到 `detail_col` 的一行值；空计数写 None（保持单元格为空）。
        """
        row: list[Any] = [None] * (plan.detail_col + 1)
        col_year, col_month, col_period, col_role = plan.prefix_cols
        row[col_year] = self.period.year
        row[col_month] = self.period.month
        row[col_period] = self.period.text()
        row[col_role] = self.role
        for name, col in plan.module_cols.items():
            if self.counts.get(name):
                row[col] = self.counts[name]
        # 零值留空（与线上表已有行一致），不写 0 污染视图
        row[plan.total_col] = self.total or None
        row[plan.detail_col] = self.details or None
        return row


class SummaryPlan(BaseModel):
    """一次写表计划（聚合）。

    Attributes:
        sheet_id: 目标页签 ID。
        start_row: 起始行（1 基）。
        summaries: 待写入的各人员类型汇总（顺序即写行顺序）。
        overwriting: True 表示覆盖已有行，False 表示追加新行。
    """

    sheet_id: str
    start_row: int
    summaries: list[RoleSummary] = Field(default_factory=list)
    overwriting: bool = False

    def values(self, plan: ColumnPlan) -> list[list[Any]]:
        """铺出待写入的二维值矩阵。

        Args:
            plan: 列契约。

        Returns:
            每行一个列表，行数 = `len(summaries)`。
        """
        return [item.to_row(plan) for item in self.summaries]

    def a1_range(self, plan: ColumnPlan) -> str:
        """给出写入区间（A1 记法，含页签 ID）。

        Args:
            plan: 列契约。

        Returns:
            形如 `PTLscI!A6:N9`。
        """
        end_row = self.start_row + max(len(self.summaries) - 1, 0)
        return (
            f"{self.sheet_id}!A{self.start_row}:"
            f"{column_letter(plan.detail_col)}{end_row}"
        )
