"""Dify 只跑视觉节点：上传图 → 跑工作流 → 取 `image_facts_text`。

判定已挪到本地模型（`judge_llm`）。这里只负责「看图说事实」，不解析类目结论，
所以 Dify 侧工作流应当**只保留视觉节点**；若仍留着判断节点，它的输出会被忽略。
"""

from __future__ import annotations

from typing import Any

from automation_portal_common.ai import AiClientError
from automation_portal_common.clients import DifyClient
from automation_portal_common.errors import ValidationError

from ..models import Candidate, ProductDraft
from ..utils.logkit import make_logger
from .dify_contract import (
    build_vision_user_prompt,
    first_image,
    load_prompt,
    resolve_focus_for_name,
)
from .image_prep import ImagePrepError, prepare_image

__all__ = ["DifyVision"]

_USER = "product_category_v3"


class DifyVision:
    """视觉节点适配器。

    Attributes:
        dify: Dify 客户端。
        focus_map: 一级类目 → 定点观察重点（`classifier.json::focus_by_level1`）。
    """

    def __init__(
        self,
        dify: DifyClient,
        *,
        focus_map: dict[str, str] | None = None,
        logger: Any = None,
    ) -> None:
        """初始化。

        Args:
            dify: Dify 客户端。
            focus_map: 候选一级命中时追加到观察重点的映射。
            logger: 日志器；None 时用标准 logging。
        """
        self.dify = dify
        self._focus_map = dict(focus_map or {})
        self._log = logger if logger is not None else make_logger(name="vision")

    def inputs(
        self,
        draft: ProductDraft,
        candidates: tuple[Candidate, ...] = (),
        *,
        file_id: str,
    ) -> dict[str, Any]:
        """拼 Start 节点输入（3 个变量：图片 + system + user）。"""
        return {
            # 单文件变量要传**对象**，不是数组：Dify 会回 400 must be a file
            "product_image": {
                "type": "image",
                "transfer_method": "local_file",
                "upload_file_id": file_id,
            },
            "vision_system_prompt": load_prompt("vision_system"),
            "vision_user_prompt": build_vision_user_prompt(
                draft, focus=resolve_focus_for_name(draft.product_name, self._focus_map)
            ),
        }

    def fetch_facts(
        self, draft: ProductDraft, *, candidates: tuple[Candidate, ...] = ()
    ) -> str | None:
        """取图片事实文本。

        任何一步失败都返回 None（由调用方记未处理），不让单个产品拖垮整批。

        Args:
            draft: 采购表草稿。
            candidates: 上一轮召回候选（用于定点观察重点；首次可为空）。

        Returns:
            图片事实文本；没图、调用失败或输出为空时返回 None。
        """
        image = first_image(draft)
        if image is None:
            self._log.warning(f"{draft.product_name}：没有产品图，无法提取事实")
            return None
        try:
            # 必须先压缩：WPS 原图实测 4000×4000 / 11.7 MB，直传会 413
            upload = prepare_image(image)
            file_id = self.dify.upload_file(upload, user=_USER)
            body = self.dify.run_workflow(
                self.inputs(draft, candidates, file_id=file_id), user=_USER
            )
        except (AiClientError, ValidationError, OSError, ValueError, ImagePrepError) as exc:
            self._log.error(f"{draft.product_name}：Dify 视觉调用失败 {exc}")
            return None
        outputs = DifyClient.extract_outputs(body)
        facts = str(outputs.get("image_facts_text") or "").strip()
        if not facts:
            self._log.warning(f"{draft.product_name}：视觉节点没有输出 image_facts_text")
            return None
        return facts
