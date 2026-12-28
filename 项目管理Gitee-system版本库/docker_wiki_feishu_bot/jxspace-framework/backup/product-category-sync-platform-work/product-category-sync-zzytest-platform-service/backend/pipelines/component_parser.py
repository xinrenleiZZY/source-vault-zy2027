"""Extract quantity-free component names from procurement content cells."""

from __future__ import annotations

import re
from typing import Iterable

from ..utils.text_normalize import cell_text, norm_key

__all__ = ["parse_component_name", "parse_component_names"]

_ITEM_SPLIT_RE = re.compile(r"[\n\r+＋、]+")
_LEADING_INDEX_RE = re.compile(r"^\s*\d+\s*[.、．]\s*")
_STOP_RE = re.compile(r"[，,：:；;。]")
_QTY_HEAD_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*"
    r"(?:米长|厘米长|cm长|mm长|m长|个|条|张|份|卷|片|只|套|对|包|颗|支|款|粒|枚|色"
    r"|厘米|毫米|cm|mm|米|m|kg|g|寸|丝|pcs|sets|set)?",
    re.IGNORECASE,
)
_COUNT_HEAD_RE = re.compile(r"^(?:一共|共|每|一版|1版|一套|1套)\s*")
_FILLER_HEAD_RE = re.compile(r"^(?:款|各|装|的|设计)+")
_FILLER_TAIL_RE = re.compile(r"(?:各|款|装|左右|以上)+$")
_QTY_TAIL_RE = re.compile(
    r"\s*(?:各|每)?\s*\d+(?:\.\d+)?\s*"
    r"(?:个|条|张|份|卷|片|只|套|对|包|颗|支|款)?\s*$",
    re.IGNORECASE,
)
_STAR_QTY_RE = re.compile(r"\s*[*＊]\s*\d+(?:\.\d+)?\s*$")
_PAREN_NOISE_RE = re.compile(
    r"[（(](?=[^）)]*(?:\d|款|材质|尺寸|参考|规格)).*$",
    re.I,
)
# 整块删掉带数字的括号注释：【约660颗】、（每款2pcs）…
_BRACKET_NOISE_RE = re.compile(r"[（(\[【][^）)\]】]*\d[^）)\]】]*[）)\]】]")
# 尾巴上的数量（含「每款 2pcs」「500粒」「×约660条」这类写法）。
_TAIL_QTY_UNIT_RE = re.compile(
    r"\s*(?:[×x*＊]|每|各)?\s*(?:款|包)?\s*\d+(?:\.\d+)?\s*"
    r"(?:pcs|sets?|个|条|张|份|卷|片|只|套|对|包|颗|支|款|粒|枚)?\s*$",
    re.I,
)
_TAIL_NOISE_RE = re.compile(r"(?:如下|如上|具体|另说|待定)$")
_ASIN_RE = re.compile(r"^b0[a-z0-9]{8}$", re.I)
_LEADING_SPEC_RE = re.compile(
    r"^\s*\d+(?:\.\d+)?(?:\s*[*x×]\s*\d+(?:\.\d+)?)*\s*"
    r"(?:cm|mm|m|kg|g|厘米|毫米|米|寸|丝)?\s*",
    re.I,
)
_META_HEADS = (
    "材质",
    "尺寸",
    "规格",
    "包装",
    "印刷",
    "图案",
    "颜色",
    "重量",
    "设计",
    "单面",
    "双面",
    "覆亮膜",
    "过光油",
    "需要",
    "质检",
    "正面",
    "背面",
    "背后",
    "中间",
    "小配件",
    "具体",
    "参考",
)
_META_CONTAINS = (
    "边缘",
    "切割",
    "折痕",
    "印刷",
    "覆亮膜",
    "过光油",
    "打孔",
    "穿好",
    "质检",
    "不掉落",
    "子配件不要漏",
)
_COLOR_ONLY_RE = re.compile(
    r"^(?:红|黄|蓝|绿|白|黑|紫|粉|橙|灰|棕|金|银|彩|玫红|米|透明)色?$"
)
# 去掉数量后还带着尺寸/重量的片段（直径0.5cm、长30cm宽3mm）不是配件名。
_DIMENSION_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:cm|mm|m|厘米|毫米|米|寸|kg|g|克)", re.I)
# 「金黄色」这类带「色」后缀的颜色词。
_COLOR_CHARS = frozenset("红黄蓝绿白黑紫粉橙灰棕金银彩玫米透明")


def _is_color_only(body: str) -> bool:
    """是不是纯颜色描述（金黄色 / 玫红色 / 橙色系混装…）。"""
    if _COLOR_ONLY_RE.match(body):
        return True
    if len(body) > 6:
        return False
    core = body
    for word in ("色系", "混装", "混色", "混", "色"):
        core = core.replace(word, "")
    core = "".join(ch for ch in core if ch not in _COLOR_CHARS)
    return not core.strip()


def _strip_count(body: str) -> str:
    """Remove leading counts and trailing quantities without keeping numbers."""
    body = _COUNT_HEAD_RE.sub("", body)
    for _round in range(4):
        stripped = _QTY_HEAD_RE.sub("", body)
        stripped = _FILLER_HEAD_RE.sub("", stripped)
        stripped = _LEADING_SPEC_RE.sub("", stripped).lstrip(" *x×X")
        if stripped == body:
            break
        body = stripped
    for _round in range(3):
        trimmed = _STAR_QTY_RE.sub("", body)
        trimmed = _QTY_TAIL_RE.sub("", trimmed)
        trimmed = _TAIL_QTY_UNIT_RE.sub("", trimmed)
        trimmed = _FILLER_TAIL_RE.sub("", trimmed)
        trimmed = _TAIL_NOISE_RE.sub("", trimmed)
        if trimmed == body:
            break
        body = trimmed
    return body.strip(" *＊")


def _parse_fragment(fragment: str, generic: set[str]) -> str | None:
    """Parse one explicit component fragment."""
    body = _LEADING_INDEX_RE.sub("", cell_text(fragment))
    if not body or _ASIN_RE.fullmatch(body):
        return None
    body = _STOP_RE.split(body)[0]
    body = _BRACKET_NOISE_RE.sub("", body)
    body = _PAREN_NOISE_RE.sub("", body).lstrip("（(")
    if body.startswith(_META_HEADS) or any(word in body for word in _META_CONTAINS):
        return None
    if "的" in body:
        tail = body.rsplit("的", 1)[1].strip()
        if 2 <= len(tail) <= 12:
            body = tail
    body = _strip_count(body)
    if body.startswith(_META_HEADS) or any(word in body for word in _META_CONTAINS):
        return None
    if (
        (len(body) < 2 and body != "笔")
        or len(body) > 12
        or body.endswith("的")
        or _COLOR_ONLY_RE.match(body)
        or _is_color_only(body)
        or _DIMENSION_RE.search(body)
    ):
        return None
    return None if norm_key(body) in generic else body


def parse_component_names(
    text: str, generic_words: Iterable[str] = ()
) -> tuple[str, ...]:
    """Return unique component names from one procurement content cell.

    Newlines, plus signs and enumeration commas split components. Quantities,
    dimensions and process descriptions are removed because the vision model
    should identify object names, not validate counts.
    """
    generic = {norm_key(str(word)) for word in generic_words}
    names: list[str] = []
    for fragment in _ITEM_SPLIT_RE.split(cell_text(text)):
        name = _parse_fragment(fragment, generic)
        if name and name not in names:
            names.append(name)
    return tuple(names)


def parse_component_name(
    text: str, generic_words: Iterable[str] = ()
) -> str | None:
    """Backward-compatible single-name parser returning the first component."""
    names = parse_component_names(text, generic_words)
    return names[0] if names else None
