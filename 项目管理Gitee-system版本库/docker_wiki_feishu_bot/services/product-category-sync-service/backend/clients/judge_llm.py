"""本地模型（DeepSeek）做判定：拼 prompt → 调 chat → 解析成 `AnalysisResult`。

判定与视觉彻底分开：视觉只给事实，这里只做「按事实 + 候选 + 采购表选类目」。
解析沿用 `dify_contract.parse_classification`（9 键严格契约），所以
真实环境与本地单测可以共用同一套校验。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from ..models import Candidate, CategorySource, ProductDraft
from ..utils.logkit import make_logger
from ..pipelines.plan_builder import AnalysisResult
from ..pipelines.result_audit import (
    conflict_detail as _conflict_detail,
    material_naming_conflict as _material_naming_conflict,
    naming_conflict as _naming_conflict,
    reuse_conflict as _reuse_conflict,
)
from .dify_contract import (
    MAX_PATHS,
    bundle_items,
    build_judge_user_prompt,
    clean_optional,
    load_prompt,
    normalize_levels,
    parse_classification,
)
from .llm_client import ChatClient, LlmClientError

__all__ = ["LlmJudge"]

# 输出不合契约（模型把思考当正文吐出来）时追加的强制指令，只影响重试那一次。
RETRY_HINT = "\n\n（只输出一个 JSON 对象，不要任何说明、解释或思考文字）"
# 判定最多尝试次数（含首次）：冲突后会多问几次，模型“时用时不用”时靠次数兜底。
_MAX_ATTEMPTS = 3
_CONFLICT_HINT = (
    "\n\n（上一次判定有问题：{detail}。请按系统提示重新判定："
    "除被点名的字段外，保持上一次的其他字段不变；只输出一个 JSON 对象。）"
)


class LlmJudge:
    """用本地模型产出判定结论。

    Attributes:
        chat: OpenAI 兼容的对话客户端。
        max_paths: 候选条数上限。
        max_tokens: 输出上限（判定 JSON 一般 400 字内，留余量防 thinking 吃掉）。
    """

    def __init__(
        self,
        chat: ChatClient,
        *,
        max_paths: int = MAX_PATHS,
        max_tokens: int = 4000,
        logger: Any = None,
        rules: Any = None,
        index: Any = None,
    ) -> None:
        """初始化。

        Args:
            chat: 对话客户端。
            max_paths: 候选条数上限。
            max_tokens: 输出 token 上限（推理型模型会先吃 reasoning，留足余量）。
            logger: 日志器；None 时用标准 logging。
            rules: 规则视图（新建类目名体检用）；None 则跳过命名体检。
            index: 类目知识库（闸门级复核：假复用、配件来源、件数等）。
        """
        self.chat = chat
        self.max_paths = max_paths
        self.max_tokens = max_tokens
        self.rules = rules
        self.index = index
        self._log = logger if logger is not None else make_logger(name="judge")

    def user_prompt(
        self,
        draft: ProductDraft,
        candidates: Sequence[Candidate],
        *,
        recall_empty: bool,
        existing_level1: Sequence[str],
        facts: str,
    ) -> str:
        """拼判定节点的 User Prompt（图片事实 + 候选 + 采购表各列）。"""
        body = build_judge_user_prompt(
            draft,
            candidates,
            recall_empty=recall_empty,
            existing_level1=existing_level1,
            max_paths=self.max_paths,
        )
        return f"图片事实：\n{facts}\n\n{body}"

    def judge(
        self,
        draft: ProductDraft,
        candidates: Sequence[Candidate],
        *,
        recall_empty: bool,
        existing_level1: Sequence[str],
        facts: str,
    ) -> AnalysisResult | None:
        """调模型并解析；失败返回 None（调用方记未处理）。

        Args:
            draft: 采购表草稿。
            candidates: 本产品召回候选。
            recall_empty: 五层召回是否全空。
            existing_level1: 全部现有一级类目名。
            facts: 视觉节点输出的图片事实。

        Returns:
            判定结果；全部尝试都失败或输出不合契约时返回 None。
            （本地复核仍不过时会把 status 改为 need_review，不把错类目当可用结论送出）
        """
        user = self.user_prompt(
            draft,
            candidates,
            recall_empty=recall_empty,
            existing_level1=existing_level1,
            facts=facts,
        )
        feedback = ""
        last_valid: AnalysisResult | None = None
        for attempt in range(_MAX_ATTEMPTS):
            prompt = user if attempt == 0 else user + (feedback or RETRY_HINT)
            try:
                raw = self.chat.complete(
                    load_prompt("judge_system"), prompt, max_tokens=self.max_tokens
                )
            except LlmClientError as exc:
                self._log.error(f"{draft.product_name}：本地判定调用失败 {exc}")
                return None
            payload = parse_classification(raw)
            if payload is None:
                self._log.warning(
                    f"{draft.product_name}：判定输出不合契约（第 {attempt + 1} 次）{raw[:120]}"
                )
                feedback = RETRY_HINT
                continue
            result = to_result(payload, facts)
            last_valid = result
            detail = _conflict_detail(result, draft, self.rules, self.index)
            if not detail:
                return result
            if attempt + 1 < _MAX_ATTEMPTS:
                self._log.warning(
                    f"{draft.product_name}：判定冲突，重判（第 {attempt + 1} 次不过）：{detail}"
                )
                feedback = _CONFLICT_HINT.format(detail=detail)
                continue
            self._log.warning(f"{draft.product_name}：重判后仍冲突，转待复核：{detail}")
            return replace(
                result,
                status="need_review",
                level1=None,
                level2=None,
                level3=None,
                bundle_items=(),
                reason=f"{result.reason}（本地复核未过：{detail}）",
            )
        return last_valid


def to_result(payload: Mapping[str, Any], facts: str) -> AnalysisResult:
    """把合法 payload 转成 `AnalysisResult`。

    Args:
        payload: 合法的判断输出（9 键严格集合）。
        facts: 视觉节点原始事实。

    Returns:
        判断结果。
    """
    status = str(payload.get("status") or "").strip().lower() or "need_review"
    source = str(payload.get("category_source") or "reused").strip().lower()
    level1, level2, level3 = normalize_levels(
        payload.get("level1_category"),
        payload.get("level2_category"),
        payload.get("level3_category"),
    )
    return AnalysisResult(
        status=status,
        level1=level1,
        level2=level2,
        level3=level3,
        bundle_items=bundle_items(payload),
        category_source=(
            CategorySource.PROPOSED
            if source == CategorySource.PROPOSED.value
            else CategorySource.REUSED
        ),
        reason=str(payload.get("reason") or ""),
        image_facts_text=facts,
        reference_product_name=clean_optional(payload.get("reference_product_name")),
    )
