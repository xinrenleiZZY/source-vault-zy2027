"""领域模型导出（对外只暴露这一层，内部实现不跨模块引用）。"""
from .draft import BundleItem, BundleSource, CategoryNamingRule, ProductDraft
from .plan import Candidate, CategorySource, ClassificationPlan, Decision
from .report import DuplicateItem, RunReport, UnprocessedItem
from .taxonomy import CategoryIndex, CategoryNode, CategoryPath

__all__ = [
    "BundleItem",
    "BundleSource",
    "Candidate",
    "CategoryIndex",
    "CategoryNamingRule",
    "CategoryNode",
    "CategoryPath",
    "CategorySource",
    "ClassificationPlan",
    "Decision",
    "DuplicateItem",
    "ProductDraft",
    "RunReport",
    "UnprocessedItem",
]
