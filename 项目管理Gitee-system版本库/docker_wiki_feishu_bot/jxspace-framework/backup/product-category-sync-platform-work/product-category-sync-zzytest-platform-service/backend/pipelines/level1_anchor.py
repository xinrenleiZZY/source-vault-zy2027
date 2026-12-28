"""Keep explicitly named existing level-1 families in the candidate pool."""

from __future__ import annotations

from typing import Mapping, Sequence

from ..models import Candidate, CategoryIndex
from ..utils.text_normalize import normalize

__all__ = ["anchor_candidates"]

_ANCHOR_SCORE = 0.88
_MAX_EXTRA = 2


def anchor_candidates(
    product_name: str,
    index: CategoryIndex,
    core_of: Mapping[str, tuple[str, str]],
    existing: Sequence[Candidate],
) -> tuple[Candidate, ...]:
    """Add paths whose level-1 qualifier is explicitly present in the product name."""
    product = normalize(product_name)
    seen_paths = {
        (item.path.level1, item.path.level2, item.path.level3) for item in existing
    }
    anchors: list[tuple[int, str]] = []
    for name in index.level1_names:
        key = normalize(name)
        core, qualifier = core_of.get(key, (key, ""))
        if qualifier and len(qualifier) >= 2 and qualifier in product:
            anchors.append((len(qualifier), name))
        elif key in product:
            anchors.append((len(key), name))
    anchors.sort(reverse=True)
    anchor_names = [name for _length, name in anchors[:2]]
    extra: list[Candidate] = []
    for name in anchor_names:
        for node in index.nodes:
            if node.path.level1 != name:
                continue
            key = (node.path.level1, node.path.level2, node.path.level3)
            if key in seen_paths:
                continue
            seen_paths.add(key)
            extra.append(
                Candidate(
                    path=node.path,
                    score=_ANCHOR_SCORE,
                    hit_reason="产品名一级锚点",
                    source_row=node.row_no,
                    fixed_bundle=node.fixed_bundle,
                )
            )
            if len(extra) >= _MAX_EXTRA:
                return tuple(extra)
    return tuple(extra)
