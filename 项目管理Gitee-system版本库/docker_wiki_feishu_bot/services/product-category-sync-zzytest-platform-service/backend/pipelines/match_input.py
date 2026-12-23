"""按产品名把待分类产品匹配到 `input/` 里的采购对接表。

文件名与 H 列产品名**不是包含关系**：`涂色礼盒采购对接表模版.xlsx` 对应的是
H 列 `万圣节涂色房子小礼盒`，文件名里根本没有这个产品名。所以用**双向字符覆盖**
（哪边短就用哪边当分母）打分，再全局贪心分配，避免一个文件被多个产品抢走。

只做匹配，不解析文件内容 —— 解析是 `draft_loader` 的事。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Sequence

from ..utils.text_normalize import normalize
from .char_match import char_coverage

__all__ = ["match_inputs", "score_pair"]

# 文件名噪声：模板后缀、作者名、年份版本。去掉后再比。
_NOISE_WORDS = ("采购对接表", "采购对接", "采购表", "对接表", "模板", "模版", "徐鑫玲")
_YEAR_RE = re.compile(r"(?:20\d{2}|\d{2})(?:\d{4})?(?:版)?")
_SITE_RE = re.compile(r"[-_—]+")


def _clean(text: str) -> str:
    """归一化并剔除文件名噪声。

    Args:
        text: 原始文件名（含扩展名）或产品名。

    Returns:
        用于比对的文本。
    """
    body = Path(text).stem if text.lower().endswith((".xlsx", ".xls")) else text
    body = normalize(body)
    for word in _NOISE_WORDS:
        body = body.replace(normalize(word), "")
    body = _YEAR_RE.sub("", body)
    body = _SITE_RE.sub("", body)
    return body.strip()


def score_pair(product_name: str, file_path: Path) -> float:
    """产品名与文件名的匹配分（双向字符覆盖取大）。

    用双向的原因是两边长短悬殊：`涂色礼盒`（4 字）对
    `万圣节涂色房子小礼盒`（11 字），单向只有 0.36，反向是 1.0。

    Args:
        product_name: H 列产品名。
        file_path: 采购对接表路径。

    Returns:
        `[0, 1]` 的分数。
    """
    left = _clean(product_name)
    right = _clean(str(file_path))
    if not left or not right:
        return 0.0
    return max(char_coverage(left, right), char_coverage(right, left))


def match_inputs(
    product_names: Sequence[str],
    files: Sequence[Path],
    *,
    floor: float = 0.6,
) -> tuple[dict[str, Path], list[str]]:
    """把产品名批量匹配到文件，一个文件最多用一次。

    Args:
        product_names: 待匹配的产品名（保持批内顺序）。
        files: 候选采购对接表。
        floor: 匹配分下限，低于此分不分配。

    Returns:
        `({产品名: 文件}, [未匹配到的产品名])`。
    """
    pairs = [
        (score_pair(name, path), name, path) for name in product_names for path in files
    ]
    pairs.sort(key=lambda item: (-item[0], item[1], str(item[2])))
    used_files: set[Path] = set()
    matched: dict[str, Path] = {}
    for score, name, path in pairs:
        if score < floor or name in matched or path in used_files:
            continue
        matched[name] = path
        used_files.add(path)
    unmatched = [name for name in product_names if name not in matched]
    return matched, unmatched
