"""类目命名校验：R4 核心词在尾 / R5 统一序列 / R7 主题色不入名。

只做**判定**，不改名 —— 改名由生成的候选值决定，本模块负责回答
「这个名字违反了哪条规则、违反在哪个词上」，供闸门拦截与提示词反馈。

R5 的硬约束（方案 §4.1 与基线 `must_not_flag` 共同确定）：
- `DIY` 恒在第一位（**大小写不敏感**，2026-12-19 口径：`diy` / `Diy` / `DIY` 均合规）；
- **形状在材质之前**（`长方体塑料灯盒子` ✓ / `塑料长方体灯盒子` ✗）；
- 其他修饰词之间不强制先后，但都必须在**核心词**之前（R4）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..utils.text_normalize import cell_text, strip_quantity_version
from .ruleset import Ruleset

__all__ = ["NamingIssue", "check_naming", "is_compliant"]


@dataclass(frozen=True)
class NamingIssue:
    """一条命名违规。

    Attributes:
        code: 违规码（`R4_CORE_NOT_TAIL` / `R5_DIY_NOT_FIRST` / `R5_ORDER` / `R7_THEME` …）。
        message: 可直接给人看的一句话。
        token: 触发违规的词，便于在提示词里点名。
    """

    code: str
    message: str
    token: str = ""


def _earliest(folded: str, vocab: list[str]) -> tuple[int, str] | None:
    """在已 casefold 的名字里找词表中最靠前出现的词（同位置取最长）。

    Args:
        folded: 已 casefold 的名称。
        vocab: 词表。

    Returns:
        `(起始位置, 原词)`；词表里没有任何词出现时返回 None。
    """
    best: tuple[int, str] | None = None
    for word in vocab:
        probe = str(word).casefold()
        if not probe:
            continue
        index = folded.find(probe)
        if index < 0:
            continue
        if best is None or index < best[0] or (index == best[0] and len(probe) > len(best[1])):
            best = (index, str(word))
    return best


def _check_diy(raw: str, core_word: str, rules: Ruleset) -> list[NamingIssue]:
    """R5：`DIY` 恒在最前（大小写不敏感）。

    当 `DIY` 属于完整上级核心词时（如核心词 `DIY手工套装`），
    核心词必须置末，因此前置特色词可以出现在它之前；仅额外添加的
    独立 DIY 前缀受“恒在最前”约束。

    Args:
        raw: 原始名称（保留大小写；比较时会 casefold）。
        rules: 规则视图。

    Returns:
        违规列表。
    """
    probe = raw.casefold()
    core = core_word.casefold()
    if core:
        core_index = probe.rfind(core)
        if core_index >= 0:
            probe = (
                probe[:core_index]
                + ("\u0000" * len(core))
                + probe[core_index + len(core) :]
            )
    tokens = sorted(
        {str(t).casefold() for t in rules.classifier.get("diy_tokens", []) if str(t)}
    )
    found = [probe.find(token) for token in tokens if probe.find(token) >= 0]
    if not found:
        return []
    index = min(found)
    if index == 0:
        return []
    return [
        NamingIssue(
            "R5_DIY_NOT_FIRST",
            f"「DIY」必须放在最前（现在在第 {index + 1} 个字）",
            "DIY",
        )
    ]


# 核心词之后的合法「数量 + 件套」写法：`7件套`、`100pcs`、`29个装`。
_SET_QTY_HEAD_RE = re.compile(
    r"^\s*\d+(?:\.\d+)?\s*"
    r"(?:件套|件装|套装|个装|pcs|sets|set|个|条|张|卷|片|只|套|对|包|款)?",
    re.IGNORECASE,
)


def _strip_tail_noise(tail: str, suffixes: tuple[str, ...]) -> str:
    """剥掉核心词之后的合法后缀：套装 / 件套，以及数量（`7件套`、`100pcs`、`29个装`）。

    顺序不敏感 —— 先剥数量再剥后缀、或反过来都要能剥干净，
    否则 `浴帘套装7件套` 这种与表内已有命名同款的写法会被误判违规。

    Args:
        tail: 核心词之后的残留文本（已按 `+` 截断）。
        suffixes: `classifier.json::set_suffixes`（已 casefold）。

    Returns:
        剥完后的残留；为空表示合规。
    """
    text = tail
    for _ in range(3):
        before = text
        for suffix in suffixes:
            if suffix and text.startswith(suffix):
                text = text[len(suffix) :]
                break
        text = _SET_QTY_HEAD_RE.sub("", text).strip()
        text = strip_quantity_version(text).strip()
        if text == before:
            break
    return text


def _check_core_tail(folded: str, core_word: str, rules: Ruleset) -> list[NamingIssue]:
    """R4：核心词之后只允许跟套装、件套、装饰或数量后缀。

    `+` 组合类目的后续部分属于另一个类目（`笔袋+钥匙扣`），不参与本层判定；
    `手环100pcs` 的 `100pcs` 是数量，同样不算修饰词后置。
    `浴帘套装7件套` 这类「数字+件套」也算合法后缀（表里已有 8/6/4 件套同款命名）。
    `装饰`与`套装/件套`一样可作为核心词后的合法后缀。

    Args:
        folded: 已 casefold 的名称。
        core_word: 核心品类词；为空则跳过该条判定。
        rules: 规则视图。

    Returns:
        违规列表（0 或 1 条）。
    """
    core = core_word.casefold()
    if not core:
        return []
    index = folded.rfind(core)
    if index < 0:
        return [NamingIssue("R4_CORE_MISSING", f"名称里不含核心词「{core_word}」", core_word)]
    suffix_words = rules.classifier.get(
        "core_tail_suffixes", rules.classifier.get("set_suffixes", [])
    )
    suffixes = tuple(str(s).casefold() for s in suffix_words)
    tail = _strip_tail_noise(folded[index + len(core) :].split("+")[0], suffixes)
    if tail:
        return [
            NamingIssue(
                "R4_CORE_NOT_TAIL",
                f"核心词「{core_word}」之后还有「{tail}」，修饰词不得后置",
                tail,
            )
        ]
    return []


def _check_order(folded: str, rules: Ruleset) -> list[NamingIssue]:
    """R5：形状必须排在材质之前。

    只判这一对，不要求九类严格单调 —— 基线 `must_not_flag` 里
    `立体毛毡横幅` 是合规的（立体=工艺、毛毡=材质，两者先后不限），
    真正被点名违规的是 `塑料长方体灯盒子`（材质跑到形状前）。
    其余修饰词只需位于核心词之前，那条由 R4 负责。

    Args:
        folded: 已 casefold 的名称。
        rules: 规则视图。

    Returns:
        违规列表（0 或 1 条）。
    """
    shape = _earliest(folded, list(rules.classifier.get("shape_words", [])))
    material = _earliest(folded, list(rules.classifier.get("material_words", [])))
    if shape is None or material is None or shape[0] < material[0]:
        return []
    return [
        NamingIssue(
            "R5_ORDER",
            f"「{shape[1]}」（形状）应排在「{material[1]}」（材质）之前",
            shape[1],
        )
    ]


def _check_combo(
    raw: str, folded: str, rules: Ruleset, *, allow_plus: bool
) -> list[NamingIssue]:
    """R7：旧类目沿用 ``+``；新建名称不得用 ``+`` 或「和」。

    Args:
        folded: 已 casefold 的名称。
        rules: 规则视图（取 `bundle_combo_word`）。

    Returns:
        违规列表（0 或 1 条）。
    """
    word = str(rules.classifier.get("bundle_combo_word", "")).strip()
    issues: list[NamingIssue] = []
    if word and word in folded:
        issues.append(
            NamingIssue("R7_COMBO_WORD", f"组合类目用半角 `+`，不要用「{word}」", word)
        )
    if not allow_plus and "+" in raw:
        issues.append(
            NamingIssue(
                "R7_NEW_COMBO_NOT_ALLOWED",
                "新建二三级不得用 + 拼接多个类目，请压缩为一个准确名称",
                "+",
            )
        )
    return issues


def _check_forbidden(folded: str, rules: Ruleset) -> list[NamingIssue]:
    """R7：主题词与颜色词不得作为类目差异。

    Args:
        folded: 已 casefold 的名称。
        rules: 规则视图。

    Returns:
        违规列表。
    """
    issues: list[NamingIssue] = []
    for key, code, label in (
        ("theme_words", "R7_THEME", "主题"),
        ("color_words", "R7_COLOR", "颜色"),
    ):
        hit = _earliest(folded, list(rules.classifier.get(key, [])))
        if hit is not None:
            issues.append(NamingIssue(code, f"出现{label}词「{hit[1]}」，不得写进类目名", hit[1]))
    return issues


def _mask_core(folded: str, core_word: str) -> str:
    """把核心词区间换成占位符。

    核心词内部的字不能再当修饰词：`纸灯盒子` 的 `盒子` 属核心词 `灯盒子`，
    若参与形状匹配就会误判「材质跑到形状前」。同理 `包腿桌布` 的 `布`。

    Args:
        folded: 已 casefold 的名称。
        core_word: 核心品类词。

    Returns:
        核心词被占位符替换后的文本。
    """
    core = core_word.casefold()
    if not core:
        return folded
    index = folded.rfind(core)
    if index < 0:
        return folded
    mask = "\u0000" * len(core)
    return folded[:index] + mask + folded[index + len(core) :]


def check_naming(
    name: str,
    *,
    core_word: str = "",
    rules: Ruleset,
    allow_plus: bool = True,
) -> tuple[NamingIssue, ...]:
    """校验一个类目名的命名规范。

    Args:
        name: 待校验名称（一/二/三级均可）。
        core_word: 该名称应包含的核心品类词；为空则跳过 R4、也不屏蔽任何区间。
        rules: 规则视图。

    Returns:
        违规元组；空元组表示通过。
    """
    raw = cell_text(name)
    if not raw:
        return ()
    folded = raw.casefold()
    masked = _mask_core(folded, core_word)
    issues: list[NamingIssue] = []
    issues.extend(_check_diy(raw, core_word, rules))
    issues.extend(_check_core_tail(folded, core_word, rules))
    issues.extend(_check_order(masked, rules))
    issues.extend(_check_forbidden(masked, rules))
    issues.extend(_check_combo(raw, folded, rules, allow_plus=allow_plus))
    return tuple(issues)


def is_compliant(name: str, *, core_word: str = "", rules: Ruleset) -> bool:
    """命名的便捷判断：是否没有任何违规。"""
    return not check_naming(name, core_word=core_word, rules=rules)
