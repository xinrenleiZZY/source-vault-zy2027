"""分类计划：单产品的最终判定结果（只算不写，可序列化落 ``plan.json``）。

``Decision`` 的前四个取值与 Dify 契约（``Dify契约-两节点工作流.md`` §5.2）严格一致；
「候选为空 → 新拟一级」不新增枚举，用 ``category_source=PROPOSED`` + ``recall_empty=True`` 表达。

``DUPLICATE`` 是**本地**产生的第五个值：产品算出的类目与分类表里已有行完全相同。
它不由 LLM 输出；2026-12-19 起照常写入 C/D/E/G（只是标明「与表内重复」）。
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from .draft import BundleItem, ProductDraft
from .taxonomy import CategoryPath


class Decision(str, Enum):
    """单产品的判定结论。

    `REUSED` / `PROPOSE_LOWER_LEVEL` / `NEEDS_REVIEW` / `UNCLASSIFIED` 与 LLM 输出契约一致；
    `DUPLICATE` 由本地「表内重复」检测产生（类目已在分类表里，该行不写）。
    """

    REUSED = "reused"
    PROPOSE_LOWER_LEVEL = "propose_lower_level"
    NEEDS_REVIEW = "needs_review"
    UNCLASSIFIED = "unclassified"
    DUPLICATE = "duplicate"


class CategorySource(str, Enum):
    """类目取值的来源：复用现有，还是新拟。"""

    REUSED = "reused"
    PROPOSED = "proposed"


class Candidate(BaseModel):
    """召回候选：只用于审计与提示词排序，**不直接写表**。

    Attributes:
        path: 候选类目路径。
        score: 本地召回得分（0~1），不下发给模型。
        hit_reason: 可读的命中理由，如 ``配件集相似(Jaccard=0.67)``。
        source_row: 该候选来自分类表的哪一行（1 基）。
        fixed_bundle: 该行的历史固定搭配方案（下发给判定器做配件构成比对）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: CategoryPath
    score: float = Field(ge=0.0, le=1.0)
    hit_reason: str = ""
    source_row: int = Field(ge=1)
    fixed_bundle: str = ""


class ClassificationPlan(BaseModel):
    """一个产品的完整判定结果。

    Attributes:
        draft: 来自采购对接表的产品记录。
        decision: 判定结论。
        category: 最终类目路径；``None`` 表示没有可写结论。
        category_source: 类目来自复用还是新拟。
        bundle_items: 固定搭配方案（每项都带证据来源）。
        claimed_bundle: 模型原始输出的配件名（`fixed_bundle_items` 的名字，未过本地复核）。
        candidates: 召回候选（审计用）。
        recall_empty: 五层召回是否一条都没命中（新拟的唯一前提）。
        reference_product_name: 参考产品名，仅作追溯标签。
        reason: 一句话依据，落 ``plan.json``，不写表。
        warnings: 非阻断告警（如材质抽不到、视觉事实缺字段）。
        image_facts_text: 视觉节点输出的原始事实，R8 的唯一机器可验依据。
        group_rows: 该产品对应的新表行号（1 基）；空表示没有可写目标行。
        matched_rows: 新表中实际匹配到的产品行号；即使结论不写表也保留，供重复清单追溯。
        duplicate_of_row: `decision=DUPLICATE` 时，分类表里已有那条类目的行号（供人工核对删行）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    draft: ProductDraft
    decision: Decision
    category: CategoryPath | None = None
    category_source: CategorySource = CategorySource.REUSED
    bundle_items: tuple[BundleItem, ...] = ()
    claimed_bundle: tuple[str, ...] = ()
    candidates: tuple[Candidate, ...] = ()
    recall_empty: bool = False
    reference_product_name: str | None = None
    reason: str = ""
    warnings: tuple[str, ...] = ()
    image_facts_text: str = ""
    group_rows: tuple[int, ...] = ()
    matched_rows: tuple[int, ...] = ()
    duplicate_of_row: int | None = None

    @property
    def bundle_text(self) -> str:
        """固定搭配方案的写表文本，如 ``磁贴+磁吸贴+说明书``（顺序不敏感）。"""
        return "+".join(item.name for item in self.bundle_items)

    @property
    def writable(self) -> bool:
        """是否有可写回的内容：结论可用且类目非空（新拟一级、与表内重复、待复核均可写）。"""
        if self.category is None:
            return False
        return self.decision in (
            Decision.REUSED,
            Decision.PROPOSE_LOWER_LEVEL,
            Decision.DUPLICATE,
            Decision.NEEDS_REVIEW,
        )

    @property
    def proposed_level1(self) -> bool:
        """是否是「候选为空 → 新拟一级」这条路径（供统计与日志区分）。"""
        return self.recall_empty and self.category_source is CategorySource.PROPOSED

    @property
    def duplicate(self) -> bool:
        """是否「类目与表内已有行相同」（2026-12-19 起照常写表，仅作标记）。"""
        return self.decision is Decision.DUPLICATE
