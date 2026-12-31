"""领域模型导出（对外只暴露这一层，内部实现不跨模块引用）。"""
from .draft import BundleItem, BundleSource, CategoryNamingRule, ProductDraft
from .name_check import (
    AssignRecord,
    CheckOutcome,
    LeafCategory,
    NameIssue,
    SummaryOutcome,
)
from .plan import Candidate, CategorySource, ClassificationPlan, Decision
from .report import DuplicateItem, RunReport, UnprocessedItem
from .taxonomy import CategoryIndex, CategoryNode, CategoryPath

__all__ = [
    "AssignRecord",
    "BundleItem",
    "BundleSource",
    "Candidate",
    "CategoryIndex",
    "CategoryNamingRule",
    "CategoryNode",
    "CategoryPath",
    "CategorySource",
    "CheckOutcome",
    "ClassificationPlan",
    "Decision",
    "DuplicateItem",
    "LeafCategory",
    "NameIssue",
    "ProductDraft",
    "RunReport",
    "SummaryOutcome",
    "UnprocessedItem",
]
