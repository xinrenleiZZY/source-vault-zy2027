"""计划构建期的三项表内判定（从 `plan_builder` 拆出，纯函数、无副作用）。

- **表内重复**：算出的 `(一级, 二级, 三级)` 与分类表已有行完全相同 → 该类目已登记，该行不必再写。
- **只到一级**：复用了一级却没给二级，而表里该一级下已有二级 → 分类没做完，交人工。
- **互斥细分缺证据**：选了「无X / 带X」但五处输入都没 X 的字样 → 不许猜，交人工。

口径来源（均为 2026-12-10 用户定）：
- 重复按整条三级路径比，不看固定搭配；
- 互斥细分采用**严格子串**口径（「丝带」不算「流苏」的证据）。
"""

from __future__ import annotations

import re

from ..models import CategoryIndex, CategoryPath
from ..utils.text_normalize import norm_key

__all__ = [
    "existing_row",
    "level1_has_children",
    "missing_mutex_evidence",
    "path_key",
    "set_size_mismatch",
]

# 「带流苏 / 无流苏 / 有流苏」这类互斥前缀。
_MUTEX_PREFIXES = ("无", "带", "有")
# 名称里的件数：`7件套` / `8件套`。
_SET_SIZE_RE = re.compile(r"(\d+)\s*件套")


def path_key(path: CategoryPath) -> tuple[str, str, str]:
    """类目路径的归一化三元组（空层用空串，便于整路径相等比较）。

    Args:
        path: 类目路径。

    Returns:
        `(一级, 二级, 三级)` 归一化元组。
    """
    return (
        norm_key(path.level1),
        norm_key(path.level2 or ""),
        norm_key(path.level3 or ""),
    )


def existing_row(path: CategoryPath, index: CategoryIndex) -> int | None:
    """分类表里是否已有**完全相同**（一级+二级+三级）的类目行。

    口径 B（2026-12-10 用户定）：只要三级路径完全相同就算已登记，不看固定搭配。
    二级留空时不算命中 —— 表里全是带二级的同一级，路径并不相同。

    Args:
        path: AI 算出的类目路径。
        index: 类目知识库。

    Returns:
        命中的已有行号；未命中返回 None。
    """
    key = path_key(path)
    for node in index.nodes:
        if path_key(node.path) == key:
            return node.row_no
    return None


def level1_has_children(level1: str, index: CategoryIndex) -> bool:
    """分类表里该一级下是否已经有二级类目。

    Args:
        level1: 一级类目名。
        index: 类目知识库。

    Returns:
        存在带二级的同级行则为 True。
    """
    key = norm_key(level1)
    return any(
        norm_key(node.path.level1) == key and node.path.level2 for node in index.nodes
    )


def _mutex_term(name: str, core: str = "") -> str | None:
    """取「档位词」：`无流苏风向挂` + core=`风向挂` → `流苏`。

    先剥「无/带/有」前缀，再去掉尾部核心词（二级名以核心词结尾，见命名规范 R4）；
    没前缀或剥完为空就返回 None。

    Args:
        name: 二级类目名。
        core: 核心词（这里直接用一级类目名）。

    Returns:
        档位词；不适用时 None。
    """
    for prefix in _MUTEX_PREFIXES:
        if name.startswith(prefix) and len(name) > len(prefix):
            rest = name[len(prefix) :]
            if core and rest.endswith(core) and len(rest) > len(core):
                rest = rest[: -len(core)]
            return rest or None
    return None


def _has_mutex_sibling(path: CategoryPath, index: CategoryIndex) -> bool:
    """同一级下是否存在「同档位词的另一半」（如 带流苏 ↔ 无流苏）。"""
    term = _mutex_term(path.level2 or "", path.level1)
    if term is None:
        return False
    own = norm_key(path.level2 or "")
    level1 = norm_key(path.level1)
    return any(
        norm_key(node.path.level1) == level1
        and norm_key(node.path.level2 or "") != own
        and _mutex_term(node.path.level2 or "", path.level1) == term
        for node in index.nodes
    )


def missing_mutex_evidence(
    path: CategoryPath, index: CategoryIndex, evidence: str
) -> str | None:
    """选中了「带X / 无X」却找不到 X 的任何证据。

    卡片上出现「带流苏风向挂 / 无流苏风向挂」这种互斥细分类目时，模型常常在没有任何
    证据的情况下直接选「无X」，而这个结论会被闸门当真实结果写进表（或撞上已有类目被
    当成重复而掩盖）。这里做本地复核，兜住模型漂移。

    **严格口径**（2026-12-10 用户定 A）：只在证据文本里找 `X` 本身，
    「丝带」不算「流苏」的证据 —— 宁可多进几条人工，也不要把措辞当成事实。

    Args:
        path: AI 算出的类目路径。
        index: 类目知识库（用于确认确实存在互斥兄弟）。
        evidence: 品名 + 采购条目 + 采购原文 + 包装细节 + 可见配件拼成的文本。

    Returns:
        缺证据时返回档位词（如 `流苏`）；没有互斥场景或证据齐全时返回 None。
    """
    term = _mutex_term(path.level2 or "", path.level1)
    if term is None or not _has_mutex_sibling(path, index):
        return None
    return None if norm_key(term) in norm_key(evidence) else term


def set_size_mismatch(name: str, product_name: str) -> bool:
    """名称里的「N件套」与产品名里的件数是否**跨档**。

    浴帘类目按件数分档（4/6/8 件套），7 件套不能复用 8 件套 ——
    模型很容易因为「配件构成高度重合」而按最近档位凑，这里本地复核拦一道。

    只比**双方都写了件数**的情况：任一方没写件数就不判（交给模型按规则处理）。

    Args:
        name: 选中的二级类目名（如 `浴帘套装8件套`）。
        product_name: 产品名（如 `情人节糖果色英文浴帘7件套`）。

    Returns:
        两边件数都存在且不相等 → True。
    """
    picked = set(_SET_SIZE_RE.findall(name))
    wanted = set(_SET_SIZE_RE.findall(product_name))
    if not picked or not wanted:
        return False
    return picked.isdisjoint(wanted)
