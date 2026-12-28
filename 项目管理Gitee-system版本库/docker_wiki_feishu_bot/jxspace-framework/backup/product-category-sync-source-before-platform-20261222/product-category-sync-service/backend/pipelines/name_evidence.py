"""类目名的「词源」与「同名」本地校验。

规则来源（`产品分类第三版.txt` 第 1、4 条）：通过图片和品名确认主体与一级类目；
二三级「能够在固定方案或品名中找到对应依据」。

两条检查：
1. **词源**（`evidence_conflict`）：一级不分新建还是复用都必须检查；二三级只检查本次新建。
   名称拆成词后（剔掉维度词）
   必须在「品名 / 采购内容 / 配件 / 包装 / 图片事实」里出现过；两侧都先过别名归一
   （`挂件 → 挂饰`），所以「品名写挂件、复用挂饰」不会被误判。顺序不限。
2. **同名**（`duplicate_name_conflict`）：标成新建、却和表里同一父级下已有的类目同名
   （归一后相等，含别名同义）→ 该复用而不是新建。字符近似**不做硬判**
   （实测会把「手推车装饰 / 纽扣DIY套装」误伤）。
"""

from __future__ import annotations

import re
from typing import Any, Sequence

from ..models import CategorySource, ProductDraft
from ..utils.text_normalize import normalize
from .plan_assemble import evidence_text
from .ruleset import apply_aliases

__all__ = ["duplicate_name_conflict", "evidence_conflict", "missing_tokens"]

_UNIT_RE = re.compile(r"\d+(?:\.\d+)?(?:cm|mm|pcs|PCS|个|只|张|条|套)?")

# 这些词表里的词属于「命名维度」，不需要在品名里找出处。
_VOCAB_KEYS = (
    "diy_tokens",
    "prefix_tokens",
    "size_words",
    "shape_words",
    "material_words",
    "craft_words",
    "structure_words",
    "set_suffixes",
    "core_tail_suffixes",
)
_MAX_SHOW = 4
# 拼词覆盖时每段的最短长度（2 字以内太短，什么都能湊出来）。
_MIN_PIECE = 2


def _alias_map(rules: Any) -> Any:
    """规则视图里的别名映射（没有就空）。"""
    return getattr(rules, "alias_map", {}) or {}


def _norm(text: str, rules: Any) -> str:
    """归一 + 别名归一（`挂件 → 挂饰`）。"""
    return apply_aliases(normalize(text), _alias_map(rules))


def _vocab(rules: Any) -> tuple[str, ...]:
    """命名维度词表（已归一、按长度降序，便于整词剔除）。"""
    classifier = getattr(rules, "classifier", {}) or {}
    words: set[str] = set()
    for key in _VOCAB_KEYS:
        for word in classifier.get(key) or ():
            key_text = normalize(str(word))
            if key_text:
                words.add(key_text)
    return tuple(sorted(words, key=len, reverse=True))


def _prefixes(result: Any) -> list[tuple[str, str]]:
    """`[(层级, 特色词前缀)]`：名字去掉尾部直属上级全名剩下的部分。"""
    out: list[tuple[str, str]] = []
    pairs = (
        ("二级", result.level2, result.level1),
        ("三级", result.level3, result.level2),
    )
    for label, name, parent in pairs:
        if not name or not parent:
            continue
        text = str(name)
        head = str(parent)
        if len(text) <= len(head) or not text.endswith(head):
            continue
        out.append((label, text[: -len(head)]))
    return out


def _tokens(prefix: str, vocab: Sequence[str]) -> list[str]:
    """前缀 → 需要找出处的词（按 `+` 拆段，剔掉维度词与数字）。"""
    out: list[str] = []
    for chunk in normalize(prefix).split("+"):
        text = chunk
        for word in vocab:
            text = text.replace(word, " ")
        text = _UNIT_RE.sub(" ", text)
        out.extend(part for part in text.split() if part)
    return out


def _level1_tokens(result: Any, rules: Any) -> list[tuple[str, str]]:
    """一级类目名拆出的「需要找出处的词」（已别名归一）。

    一级不分新建还是复用都检查：防止把产品误归入其他一级。
    """
    if not result.level1:
        return []
    vocab = _vocab(rules)
    return [("一级", _norm(token, rules)) for token in _tokens(str(result.level1), vocab)]


def _prefix_tokens(result: Any, rules: Any) -> list[tuple[str, str]]:
    """二三级特色词前缀拆出的词（已别名归一）。"""
    vocab = _vocab(rules)
    return [
        (label, _norm(token, rules))
        for label, prefix in _prefixes(result)
        for token in _tokens(prefix, vocab)
    ]


def _level1_evidence(draft: ProductDraft, result: Any, rules: Any) -> str:
    """一级词源的证据：**只用品名**（2026-12-21 用户口径）。

    一级类目必须直接用产品名称里的主体词；采购内容、图片事实都不能充当一级的依据。
    """
    return _norm(draft.product_name, rules)


def _covered(token: str, evidence: str) -> bool:
    """`token` 是否能由证据里的词拼出来（每段至少 2 字，词序不限）。

    品名是「秋季纽扣diy南瓜」而新建前缀是「纽扣南瓜」时，整串比不到但
    `纽扣` + `南瓜` 都在证据里 → 算有出处（2026-12-21，之前误伤转待复核）；
    凭空造的「纽扣灯」里 `灯` 不在证据里，仍然拦得住。

    Args:
        token: 已归一的待查词。
        evidence: 已归一的证据文本。

    Returns:
        True 表示整词被证据覆盖。
    """
    if not token:
        return False
    if token in evidence:
        return True
    size = len(token)
    ok = [False] * (size + 1)
    ok[size] = True
    for start in range(size - 1, -1, -1):
        for end in range(size, start + _MIN_PIECE - 1, -1):
            if ok[end] and token[start:end] in evidence:
                ok[start] = True
                break
    return ok[0]


def missing_tokens(result: Any, draft: ProductDraft, *, rules: Any) -> list[tuple[str, str]]:
    """类目名里「找不到出处」的词，返回 `[(层级, 词)]`。

    一级不分新建还是复用，都用「品名 + 视觉可见段」比对；新建二三级前缀
    才用全量证据（品名/采购/配件/包装/图片）。

    Args:
        result: AI 判断结果（提供三级类目名与图片事实）。
        draft: 采购表草稿（提供品名、采购内容、配件）。
        rules: 规则视图。

    Returns:
        找不到出处的 `(层级, 词)` 列表。
    """
    top_evidence = _level1_evidence(draft, result, rules)
    full_evidence = _norm(evidence_text(draft, result), rules)
    missing: list[tuple[str, str]] = []
    for label, token in _level1_tokens(result, rules):
        if token and not _covered(token, top_evidence):
            missing.append((label, token))
    if result.category_source is CategorySource.PROPOSED:
        for label, token in _prefix_tokens(result, rules):
            if token and not _covered(token, full_evidence):
                missing.append((label, token))
    return missing


def evidence_conflict(result: Any, draft: ProductDraft, *, rules: Any = None) -> str:
    """一级或新建二三级有「凭空造出来的词」时返回冲突说明。

    Args:
        result: AI 判断结果（提供三级类目名与图片事实）。
        draft: 采购表草稿（提供品名、采购内容、配件）。
        rules: 规则视图（取命名维度词表与别名表）。

    Returns:
        冲突说明；无问题为空串。
    """
    if rules is None or not result.level1:
        return ""
    missing = missing_tokens(result, draft, rules=rules)
    if not missing:
        return ""
    shown = "、".join(f"{label}的「{token}」" for label, token in missing[:_MAX_SHOW])
    scopes: list[str] = []
    if any(label == "一级" for label, _token in missing):
        scopes.append("一级名称只能从产品名称（品名）里取词")
    if any(label != "一级" for label, _token in missing):
        scopes.append("二三级特色词只能从品名 / 采购内容 / 配件 / 包装 / 图片可见项里取词")
    return (
        f"类目名里的词 {shown} 找不到出处；{'；'.join(scopes)}"
        "（顺序按命名规范排，不必与品名同序），不得凭空造词；"
        "请改用有出处的词，或改选现有的合规路径"
    )


def _existing_paths(index: Any, rules: Any) -> set[tuple[str, ...]]:
    """现有全部路径（已别名归一）。"""
    nodes = tuple(getattr(index, "nodes", ()) or ())
    return {
        tuple(_norm(str(part), rules) for part in node.path.as_tuple())
        for node in nodes
    }


def duplicate_name_conflict(result: Any, *, rules: Any = None, index: Any = None) -> str:
    """标成新建、但这条路径表里已经有了（含别名同义）→ 应复用而非新建。

    Args:
        result: AI 判断结果。
        rules: 规则视图（取别名表）。
        index: 类目知识库。

    Returns:
        冲突说明；无问题为空串。
    """
    if rules is None or index is None:
        return ""
    if result.category_source is not CategorySource.PROPOSED:
        return ""
    levels = [str(n) for n in (result.level1, result.level2, result.level3) if n]
    if not levels:
        return ""
    key = tuple(_norm(name, rules) for name in levels)
    if key not in _existing_paths(index, rules):
        return ""
    label = " > ".join(levels)
    return (
        f"新建的路径「{label}」表里已经有（同一个东西，含别名同义）；"
        "应把 category_source 改为 reused 并原样复用该路径，不得新建"
    )
