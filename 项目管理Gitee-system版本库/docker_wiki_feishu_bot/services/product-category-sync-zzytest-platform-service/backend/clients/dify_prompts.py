"""Dify 两节点的 User Prompt 拼装（纯函数，无 IO、不调网络）。

从 `dify_contract` 拆出：那边继续负责「End 输出解析 + Start 变量契约」，
这边只负责「发给模型的那几段文字长什么样」——两者改动频率完全不同。

约定：采购对接表提供产品与配件的业务文字，图片事实负责确认主体形态和配件是否存在。
"""

from __future__ import annotations

import json
from typing import Mapping, Sequence

from ..models import Candidate, ProductDraft

__all__ = [
    "DEFAULT_FOCUS",
    "MATERIAL_MISSING",
    "MAX_CONTENT_CHARS",
    "MAX_CONTENT_LINES",
    "MAX_FOCUS_CHARS",
    "MAX_PATHS",
    "build_candidates_json",
    "build_judge_user_prompt",
    "build_vision_user_prompt",
    "components_text",
    "content_excerpt",
    "resolve_focus",
    "resolve_focus_for_name",
]

MAX_PATHS = 10

# 采购表没填字段时的占位写法：判定器据此回退到「按形态与工艺判断」。
MATERIAL_MISSING = "未提供"

# 采购内容原文下发给判定器的上限（judge_user_prompt 总长 ≤ 3000，留余量）。
MAX_CONTENT_LINES = 12
MAX_CONTENT_CHARS = 600

# 候选自带的历史固定搭配截断长度（10 条候选 × 40 字 ≈ 400 字）。
MAX_BUNDLE_CHARS = 40

DEFAULT_FOCUS = "是否有独立配件；主体是串联悬挂、单点吊挂还是可粘贴"

# 观察重点整段上限（`vision_user_prompt` 变量上限 500，留出品名与条目的位置）。
MAX_FOCUS_CHARS = 400


def resolve_focus(
    candidates: Sequence[Candidate],
    focus_map: Mapping[str, str] | None,
    *,
    base: str = DEFAULT_FOCUS,
    max_chars: int = MAX_FOCUS_CHARS,
) -> str:
    """按**候选里出现的一级类目**追加定点观察重点。

    为什么要按候选查：视觉节点在判定之前跑，那时还不知道一级类目，但召回已经跑完了——
    用候选一级去查 `classifier.json::focus_by_level1`，命中才追加。
    没命中就原样返回 `base`，**不影响其它产品**（避免把提示词写成全局偏见）。

    Args:
        candidates: 已排序的召回候选。
        focus_map: 一级类目 → 观察重点；None 或空表示不追加。
        base: 通用观察重点。
        max_chars: 整段字符上限。

    Returns:
        拼好的观察重点（超长截断）。
    """
    if not focus_map:
        return base
    hints: list[str] = []
    for item in candidates:
        hint = focus_map.get(item.path.level1)
        if hint and hint not in hints:
            hints.append(hint)
    return _merge_focus(base, hints, max_chars)


def resolve_focus_for_name(
    product_name: str,
    focus_map: Mapping[str, str] | None,
    *,
    base: str = DEFAULT_FOCUS,
    max_chars: int = MAX_FOCUS_CHARS,
) -> str:
    """按**产品名里的一级类目字样**追加定点观察重点。

    两阶段流程里视觉在召回之前跑（命中类目取决于图片事实），拿不到候选；
    此时用品名做一次轻量匹配（只判包含，不判相似度），命中才追加。

    Args:
        product_name: 产品名。
        focus_map: 一级类目 → 观察重点。
        base: 通用观察重点。
        max_chars: 整段字符上限。

    Returns:
        拼好的观察重点（超长截断）。
    """
    if not focus_map:
        return base
    hints = [
        hint
        for key, hint in focus_map.items()
        if key and key in product_name and hint
    ]
    return _merge_focus(base, hints, max_chars)


def _merge_focus(base: str, hints: Sequence[str], max_chars: int) -> str:
    """把命中提示去重后拼到通用观察重点后面，并截断。"""
    unique: list[str] = []
    for hint in hints:
        if hint not in unique:
            unique.append(hint)
    if not unique:
        return base
    return f"{base}；{'；'.join(unique)}"[:max_chars]


def _path_cells(candidate: Candidate) -> list[str]:
    """把类目路径铺成固定三格（缺失层填 `/`，与契约示例一致）。

    Args:
        candidate: 候选。

    Returns:
        三元素列表。
    """
    levels = list(candidate.path.as_tuple())
    return (levels + ["/"] * (3 - len(levels)))[:3]


def build_candidates_json(
    candidates: Sequence[Candidate],
    *,
    recall_empty: bool,
    existing_level1: Sequence[str],
    max_paths: int = MAX_PATHS,
) -> str:
    """拼 Start 节点的 `candidates_json`。

    **不下发得分**（本地已排好序），只给 `hit_reason` 可读短语 —— 给了分数
    模型会去算差值，反而偏离「按语义选」。`existing_level1` 任何情况下都填满：
    空召回时模型要靠它复用现有一级，否则会拟出 `吊饰`/`墙饰` 这类同义变体。

    每条路径带 `bundle`（该行历史固定搭配）：判定器靠它比对配件构成，
    否则只能看类目名，会出现「配件完全对不上也硬塞进去」。

    Args:
        candidates: 已排序的召回候选。
        recall_empty: 五层是否全空；为空时仍需先扫描全部现有一级，不能直接新拟。
        existing_level1: 全部现有一级类目名。
        max_paths: 路径条数上限。

    Returns:
        JSON 字符串。
    """
    level1_names: list[str] = []
    for item in candidates:
        if item.path.level1 not in level1_names:
            level1_names.append(item.path.level1)
    payload = {
        "level1": level1_names,
        "paths": [
            {
                "path": _path_cells(item),
                "hit_reason": item.hit_reason,
                "bundle": item.fixed_bundle[:MAX_BUNDLE_CHARS] or "/",
            }
            for item in candidates[:max_paths]
        ],
        "recall_empty": bool(recall_empty),
        "existing_level1": list(existing_level1),
    }
    return json.dumps(payload, ensure_ascii=False)


def components_text(draft: ProductDraft) -> str:
    """采购表配件条目（顿号分隔，已由 `draft_loader` 剔过报价/工期）。

    Args:
        draft: 采购表草稿。

    Returns:
        配件文本，无配件时为空串。
    """
    return "、".join(name for name in draft.components if name)


def content_excerpt(draft: ProductDraft) -> str:
    """采购内容原文节选（带行数与字数上限）。

    尺寸（`20cm`）、数量（`*5个`）、工艺（`过光油`）都在原文里，只发抽词结果的话
    判定器看不到 —— 「小号/大号灯笼」这类尺寸档就无据可选。

    Args:
        draft: 采购表草稿。

    Returns:
        前 `MAX_CONTENT_LINES` 行、最多 `MAX_CONTENT_CHARS` 字的原文。
    """
    lines = [line.strip() for line in draft.content_lines if line.strip()]
    text = "\n".join(lines[:MAX_CONTENT_LINES])
    return text[:MAX_CONTENT_CHARS] or MATERIAL_MISSING


def build_vision_user_prompt(draft: ProductDraft, *, focus: str = DEFAULT_FOCUS) -> str:
    """拼视觉节点的 User Prompt（品名 + 采购内容条目 + 观察重点）。

    采购条目**只用来回答「图上有没有」，不是事实来源**：不下发的话，模型只能拿品名
    猜「应该有啥」，于是把品名里的品类词（风向挂 / 领带套装 / 小礼盒）写进「无法确认」，
    判定器据此怀疑整个产品 —— 误拒全出在这里。

    Args:
        draft: 采购表草稿。
        focus: 观察重点（纯文本，多句用「；」连）。

    Returns:
        可直接作为输入变量下发的文本。
    """
    items = components_text(draft) or "无"
    return (
        f"产品名（仅用于引导观察重点，不是事实来源）：{draft.product_name}\n"
        f"采购内容条目（逐条判断图上有没有，不是事实来源）：{items}\n"
        f"观察重点：{focus}"
    )


def build_judge_user_prompt(
    draft: ProductDraft,
    candidates: Sequence[Candidate],
    *,
    recall_empty: bool,
    existing_level1: Sequence[str],
    max_paths: int = MAX_PATHS,
) -> str:
    """拼判断节点的 User Prompt（候选 JSON + 采购原文 + 三列标记 + 品名）。

    图片事实**不拼在这里** —— 它是 Dify 内部视觉节点的输出，本地拼进去也不会被二次解析。
    Dify 的判断节点 User Prompt 应该是：
    `图片事实：\n{{#视觉.text#}}\n\n{{#start.judge_user_prompt#}}`

    采购对接表里用户指定的列，能被判定用上的全在这里：产品内容原文（规格/尺寸）、
    是否带灯、是否带笔、包装细节。**材质不再来自采购表** —— 采购表大多数文件根本没有材质列，
    现改为由视觉节点单列「材质」字段（看得出才写），随图片事实一起下发。

    Args:
        draft: 采购表草稿。
        candidates: 召回候选。
        recall_empty: 五层召回是否全空。
        existing_level1: 全部现有一级类目名。
        max_paths: 候选条数上限。

    Returns:
        可直接作为输入变量下发的文本。
    """
    payload = build_candidates_json(
        candidates,
        recall_empty=recall_empty,
        existing_level1=existing_level1,
        max_paths=max_paths,
    )
    packaging = (draft.packaging_notes or "").strip() or MATERIAL_MISSING
    return (
        f"候选类目（JSON）：\n{payload}\n\n"
        f"采购内容配件条目：\n{components_text(draft)}\n\n"
        f"采购内容原文（规格/尺寸/数量在这里）：\n{content_excerpt(draft)}\n\n"
        f"是否带灯：{_yes_no(draft.has_light)}　是否带笔：{_yes_no(draft.has_pen)}\n\n"
        f"包装细节：{packaging}\n\n"
        f"产品名：{draft.product_name}"
    )


def _yes_no(flag: bool) -> str:
    """布尔标记转「是/否」（采购表里只有勾选，没有文字）。"""
    return "是" if flag else "否"
