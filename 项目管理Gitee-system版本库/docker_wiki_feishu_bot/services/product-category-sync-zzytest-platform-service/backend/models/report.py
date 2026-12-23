"""运行报告：一次任务的汇总统计与未处理清单。

报告只做统计聚合与对外展示，不参与任何判定；未处理清单通过页面结果表展示，
不落本地 xlsx（用户 2026-12-07 决定）。
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .plan import CategorySource, ClassificationPlan, Decision


class UnprocessedItem(BaseModel):
    """没有产出可写结论的一条记录。

    Attributes:
        product_name: 产品名（采购对接表 H 列或新表 H 列）。
        source_file: 关联文件；没有对应文件时为空。
        stage: 卡在哪一步（``mapping`` / ``parse`` / ``vision`` / ``judge`` / ``gate``）。
        reason: 可读原因，直接展示给业务方。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    product_name: str
    source_file: str = ""
    stage: str
    reason: str


class DuplicateItem(BaseModel):
    """一条「类目已在分类表里」的记录（该行应由人工删除）。

    Attributes:
        row_no: 本批里待处理的新表行号（即可删的行）。
        product_name: 产品名。
        category: 算出的类目路径，如 ``灯笼 > 小号灯笼``。
        existing_row: 分类表里已有同类目的行号。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    row_no: int = Field(ge=1)
    product_name: str
    category: str
    existing_row: int | None = None


class RunReport(BaseModel):
    """一次任务的汇总结果（写 ``run_summary.json`` 与页面指标）。

    Attributes:
        total_products: 本次应处理的记录数（有结论 + 未处理）。
        deduped: 被去重掉的产品数。
        reused: 全套复用现有类目的条数。
        proposed: 含新拟的条数（复用一级新拟下级 + 新拟一级）。
        needs_review: 需人工判定的条数。
        unclassified: 无法归类且未写入的条数。
        duplicate: 类目已在分类表里、不写入的条数。
        duplicates: 重复明细（待删行号 / 产品名 / 类目 / 已有行号）。
        written_rows: 实际写入新表的行数。
        skipped_groups: 反查不到采购对接表而跳过的组数。
        dify_calls: 视觉/判断 workflow 调用次数。
        duration_seconds: 任务耗时。
        unprocessed: 未处理明细。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_products: int = Field(default=0, ge=0)
    deduped: int = Field(default=0, ge=0)
    reused: int = Field(default=0, ge=0)
    proposed: int = Field(default=0, ge=0)
    needs_review: int = Field(default=0, ge=0)
    unclassified: int = Field(default=0, ge=0)
    duplicate: int = Field(default=0, ge=0)
    duplicates: tuple[DuplicateItem, ...] = ()
    written_rows: int = Field(default=0, ge=0)
    skipped_groups: int = Field(default=0, ge=0)
    dify_calls: int = Field(default=0, ge=0)
    duration_seconds: float = Field(default=0.0, ge=0.0)
    unprocessed: tuple[UnprocessedItem, ...] = ()

    @classmethod
    def from_plans(
        cls,
        plans: Sequence[ClassificationPlan],
        *,
        unprocessed: Sequence[UnprocessedItem] = (),
        deduped: int = 0,
        skipped_groups: int = 0,
        dify_calls: int = 0,
        duration_seconds: float = 0.0,
    ) -> RunReport:
        """按判定结果与来源汇总计数。

        Args:
            plans: 本次产出的全部分类计划。
            unprocessed: 未处理明细。
            deduped: 去重掉的产品数。
            skipped_groups: 反查不到文件而跳过的组数。
            dify_calls: 视觉/判断调用次数。
            duration_seconds: 任务耗时。

        Returns:
            填好计数的 ``RunReport``。
        """
        reused, proposed, needs_review, unclassified, duplicate = cls._count_decisions(plans)
        written_rows = sum(len(plan.group_rows) for plan in plans if plan.writable)
        return cls(
            total_products=len(plans) + len(unprocessed),
            deduped=deduped,
            reused=reused,
            proposed=proposed,
            needs_review=needs_review,
            unclassified=unclassified,
            duplicate=duplicate,
            duplicates=cls._collect_duplicates(plans),
            written_rows=written_rows,
            skipped_groups=skipped_groups,
            dify_calls=dify_calls,
            duration_seconds=duration_seconds,
            unprocessed=tuple(unprocessed),
        )

    @staticmethod
    def _collect_duplicates(
        plans: Sequence[ClassificationPlan],
    ) -> tuple[DuplicateItem, ...]:
        """把「类目已在表里」的记录抽成待删清单。

        Args:
            plans: 本次产出的全部分类计划。

        Returns:
            重复明细（每个待处理行一条）。
        """
        items: list[DuplicateItem] = []
        for plan in plans:
            if plan.decision is not Decision.DUPLICATE or plan.category is None:
                continue
            for row_no in plan.matched_rows or plan.group_rows or (0,):
                items.append(
                    DuplicateItem(
                        row_no=max(row_no, 1),
                        product_name=plan.draft.product_name,
                        category=plan.category.label(),
                        existing_row=plan.duplicate_of_row,
                    )
                )
        return tuple(items)

    @staticmethod
    def _count_decisions(
        plans: Sequence[ClassificationPlan],
    ) -> tuple[int, int, int, int, int]:
        """按判定枚举汇总计数。

        `REUSED` 但类目来源是 `PROPOSED` 的（复用一级、新拟下级）计入 `proposed`，
        不重复计入 `reused` —— 两者互斥，否则总数会对不上 `total_products`。

        Args:
            plans: 本次产出的全部分类计划。

        Returns:
            `(reused, proposed, needs_review, unclassified, duplicate)`。
        """
        counters = {
            "reused": 0,
            "proposed": 0,
            "needs_review": 0,
            "unclassified": 0,
            "duplicate": 0,
        }
        for plan in plans:
            if plan.decision is Decision.REUSED:
                key = (
                    "proposed"
                    if plan.category_source is CategorySource.PROPOSED
                    else "reused"
                )
            elif plan.decision is Decision.PROPOSE_LOWER_LEVEL:
                key = "proposed"
            elif plan.decision is Decision.NEEDS_REVIEW:
                key = "needs_review"
            elif plan.decision is Decision.DUPLICATE:
                key = "duplicate"
            else:
                key = "unclassified"
            counters[key] += 1
        return (
            counters["reused"],
            counters["proposed"],
            counters["needs_review"],
            counters["unclassified"],
            counters["duplicate"],
        )

    @property
    def ok(self) -> bool:
        """是否全部记录都拿到了可写结论（有未处理或需人工即为 False）。"""
        return not self.unprocessed and self.needs_review == 0 and self.unclassified == 0

    def as_summary(self) -> dict[str, Any]:
        """转成页面 ``result_fields`` 可直接使用的扁平字典。"""
        return {
            "total_products": self.total_products,
            "reused": self.reused,
            "proposed": self.proposed,
            "needs_review": self.needs_review,
            "unclassified": self.unclassified,
            "duplicate": self.duplicate,
            "written_rows": self.written_rows,
            "skipped_groups": self.skipped_groups,
            "dify_calls": self.dify_calls,
            "unprocessed": len(self.unprocessed),
        }
