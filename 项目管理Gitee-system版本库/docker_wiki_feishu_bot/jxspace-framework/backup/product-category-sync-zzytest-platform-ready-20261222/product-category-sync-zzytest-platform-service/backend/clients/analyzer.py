"""两阶段分析器：Dify 只做视觉，判定交给本地模型。

拆两阶段的理由（2026-12-10 用户定）：
1. 召回必须能用到图片事实（L4/L5），而候选原本在视觉之前就定死了 —— 图片层等于死代码；
2. 判定要能看「候选的历史固定搭配」，prompt 在本地更好控；
3. Dify 只跑一次视觉，判定不占 Dify 额度。

流程：`facts()` 取事实 → 调用方用事实重新召回 → `decide()` 出结论。
"""

from __future__ import annotations

from typing import Any, Sequence

from ..models import Candidate, ProductDraft
from ..pipelines.plan_builder import AnalysisResult
from ..utils.logkit import make_logger
from .judge_llm import LlmJudge
from .vision_dify import DifyVision

__all__ = ["TwoStageAnalyzer"]


class TwoStageAnalyzer:
    """把 `DifyVision` 与 `LlmJudge` 组装成 `AnalyzerPort`。

    Attributes:
        vision: Dify 视觉节点适配器。
        judge: 本地模型判定器。
    """

    def __init__(
        self, vision: DifyVision, judge: LlmJudge, *, logger: Any = None
    ) -> None:
        """初始化。

        Args:
            vision: 视觉节点适配器。
            judge: 本地模型判定器。
            logger: 日志器；None 时用标准 logging。
        """
        self.vision_adapter = vision
        self.judge_adapter = judge
        self._log = logger if logger is not None else make_logger(name="analyzer")

    def facts(self, draft: ProductDraft) -> str | None:
        """第一阶段：取图片事实（失败返回 None）。"""
        return self.vision_adapter.fetch_facts(draft)

    def decide(
        self,
        draft: ProductDraft,
        candidates: Sequence[Candidate],
        *,
        recall_empty: bool,
        existing_level1: Sequence[str],
        facts: str,
    ) -> AnalysisResult | None:
        """第二阶段：用事实 + 候选 + 采购表各列做判定。"""
        return self.judge_adapter.judge(
            draft,
            candidates,
            recall_empty=recall_empty,
            existing_level1=existing_level1,
            facts=facts,
        )
