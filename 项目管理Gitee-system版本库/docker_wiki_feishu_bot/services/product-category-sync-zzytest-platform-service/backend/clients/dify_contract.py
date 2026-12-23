"""Dify 两节点工作流的输入拼装与输出解析（纯函数，无 IO、不调网络）。

契约见 `Dify契约-两节点工作流.md` v1.3。把这段单独放一个文件，是因为
「Start 输入长什么样」和「End 输出该怎么解析」是契约的实现，改动频率与
「怎么调 HTTP」完全不同 —— 换 Dify 客户端时这里一行都不用动。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..models import BundleItem, BundleSource
from .dify_prompts import (
    DEFAULT_FOCUS,
    MATERIAL_MISSING,
    MAX_CONTENT_CHARS,
    MAX_CONTENT_LINES,
    MAX_PATHS,
    build_candidates_json,
    build_judge_user_prompt,
    build_vision_user_prompt,
    components_text,
    content_excerpt,
    resolve_focus,
    resolve_focus_for_name,
)

__all__ = [
    "DEFAULT_FOCUS",
    "EXPECTED_KEYS",
    "MATERIAL_MISSING",
    "MAX_CONTENT_CHARS",
    "MAX_CONTENT_LINES",
    "MAX_PATHS",
    "PROMPT_DIR",
    "bundle_items",
    "build_candidates_json",
    "build_judge_user_prompt",
    "build_vision_user_prompt",
    "clean_optional",
    "components_text",
    "content_excerpt",
    "first_image",
    "load_prompt",
    "normalize_levels",
    "parse_classification",
    "resolve_focus",
    "resolve_focus_for_name",
]

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"

EXPECTED_KEYS = frozenset(
    {
        "status",
        "level1_category",
        "level2_category",
        "level3_category",
        "fixed_bundle",
        "fixed_bundle_items",
        "category_source",
        "reference_product_name",
        "reason",
    }
)

# End 输出的 `source` 字符串 → 枚举（图节点只会给这三个值）。
_SOURCE_MAP: Mapping[str, BundleSource] = {
    "purchase_sheet": BundleSource.PURCHASE_SHEET,
    "image_fact": BundleSource.IMAGE_FACT,
    "both": BundleSource.BOTH,
    "product_body": BundleSource.PRODUCT_BODY,
}
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)
_THINK_RE = re.compile(r"<think>.*?</think>", re.S)
_EMPTY_MARKS = frozenset({"", "/", "null", "none", "none.", "n/a"})


def _strip_noise(text: str) -> str:
    """剥掉代码围栏与 `<think>` 推理段。

    Args:
        text: 模型原始输出。

    Returns:
        可尝试 `json.loads` 的文本。
    """
    cleaned = _THINK_RE.sub("", text or "")
    fenced = _FENCE_RE.search(cleaned)
    if fenced:
        cleaned = fenced.group(1)
    return cleaned.strip()


def clean_optional(value: Any) -> str | None:
    """把 null / `/` / 空串统一成 None。

    Args:
        value: 原始值。

    Returns:
        去空白后的字符串，或 None。
    """
    text = str(value or "").strip()
    return None if text.casefold() in _EMPTY_MARKS else text


_PATH_SPLIT_RE = re.compile(r"\s*[>＞→]+\s*")


def normalize_levels(
    level1: Any, level2: Any, level3: Any
) -> tuple[str | None, str | None, str | None]:
    """把三个层级字段里的「A > B」路径写法拆回层级（2026-12-21）。

    模型偶尔把全路径写进某一级（`level2_category="贺卡 > DIY涂色贺卡"`），
    不拆的话本地会拿「>」当类目词报「词源找不到」，白耗两轮重判。
    相邻重复的层级（`贺卡 > 贺卡`）只去重相邻项，不在这里合并层级。

    Args:
        level1: 原始一级值。
        level2: 原始二级值。
        level3: 原始三级值。

    Returns:
        `(一级, 二级, 三级)`；缺失为 None。
    """
    parts: list[str] = []
    for raw in (level1, level2, level3):
        text = clean_optional(raw)
        if not text:
            continue
        for piece in _PATH_SPLIT_RE.split(text):
            piece = piece.strip()
            if piece and (not parts or parts[-1] != piece):
                parts.append(piece)
    parts = parts[:3]
    padded: list[str | None] = [*parts, None, None, None]
    return padded[0], padded[1], padded[2]


def parse_classification(raw: Any) -> Mapping[str, Any] | None:
    """解析判断节点输出，键集合必须**严格相等**。

    多一个键或少一个键都判失败 —— 放宽一次就会有人往里面塞 `confidence`、
    `alternatives` 这类字段，下次就分不清哪些是契约、哪些是某次调试的遗留。

    Args:
        raw: `classification_json` 原始值（可能是 str 或 dict）。

    Returns:
        合法 payload；不合规返回 None。
    """
    payload: Any = raw
    if not isinstance(raw, Mapping):
        text = _strip_noise(str(raw or ""))
        if not text:
            return None
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            candidate = _extract_json_object(text)
            if candidate is None:
                return None
            payload = candidate
    if not isinstance(payload, Mapping):
        return None
    return payload if set(payload) == EXPECTED_KEYS else None


def _extract_json_object(text: str) -> Any | None:
    """从「思考 + JSON」混排的文本里抠出最后一个 JSON 对象。

    推理型模型（如 deepseek-flash）会把思考过程写在正文里再输出结果，
    直接 json.loads 必然失败。这里从每个 `{` 开始试着往后解析，取最后一个成功的。

    Args:
        text: 模型原始输出。

    Returns:
        解析出的对象；抠不出来返回 None。
    """
    decoder = json.JSONDecoder()
    found: Any | None = None
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, Mapping):
            found = value
    return found


def bundle_items(payload: Mapping[str, Any]) -> tuple[BundleItem, ...]:
    """把 `fixed_bundle_items` 转成模型对象。

    `source` 不认识的项直接丢弃 —— 来源是 R8 的唯一机器可验依据，
    认不出就不能猜。

    Args:
        payload: 合法的判断输出。

    Returns:
        配件元组。
    """
    raw = payload.get("fixed_bundle_items")
    if not isinstance(raw, (list, tuple)):
        return ()
    items: list[BundleItem] = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or "").strip()
        source = _SOURCE_MAP.get(str(entry.get("source") or "").strip().lower())
        if name and source is not None:
            items.append(BundleItem(name=name, source=source))
    return tuple(items)


def first_image(draft: ProductDraft) -> Path | None:
    """取主产品的第一张图。

    Args:
        draft: 采购表草稿。

    Returns:
        图片路径；没有图返回 None。
    """
    if not draft.image_paths:
        return None
    return Path(draft.image_paths[0])


@lru_cache(maxsize=4)
def load_prompt(name: str) -> str:
    """读 `backend/prompts/<name>.txt` 的正文。

    Prompt 放在本地而不是写在 Dify 节点里，原因：
    - 能和 `naming.py` 的校验器一起改、一起跑测试（不然两边必然脱节）；
    - 项目文档里不用再贴一份副本；
    - 改完重启即生效，不用去 Dify 重新发布。

    Args:
        name: 文件名（不带 `.txt`），如 `judge_system`。

    Returns:
        去首尾空白的 prompt 正文。

    Raises:
        FileNotFoundError: 文件不存在（属打包/部署错误，不该静默降级）。
    """
    path = PROMPT_DIR / f"{name}.txt"
    if not path.is_file():
        raise FileNotFoundError(f"缺少 prompt 文件：{path}")
    return path.read_text(encoding="utf-8").strip()
