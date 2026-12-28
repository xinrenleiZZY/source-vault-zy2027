"""规则文件加载：把 `backend/rules/` 下的三份 JSON 读成一个只读视图。

单独成模块的原因：`recall` / `naming` / `gate` 都要用同一份规则，
放在召回里会让其他模块反向依赖召回。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..utils.text_normalize import normalize

__all__ = ["Ruleset", "apply_aliases", "load_rules"]

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


@dataclass(frozen=True)
class Ruleset:
    """三份规则文件的合并视图。

    Attributes:
        classifier: `classifier.json` 原始内容。
        synonyms: `synonym_pairs.json` 原始内容。
        naming: `category_naming.json` 原始内容。
        alias_map: 别名 → 标准词形（已展开、已归一化）。
        scores: 各层得分常量。
        thresholds: 判定门槛。
    """

    classifier: Mapping[str, Any]
    synonyms: Mapping[str, Any]
    naming: Mapping[str, Any]
    alias_map: Mapping[str, str]
    scores: Mapping[str, float]
    thresholds: Mapping[str, float]


def _build_alias_map(synonyms: Mapping[str, Any]) -> dict[str, str]:
    """把 `pairs` 展开成「别名 → 标准词形」。

    Args:
        synonyms: `synonym_pairs.json` 内容。

    Returns:
        归一化后的别名映射。
    """
    alias_map: dict[str, str] = {}
    for pair in synonyms.get("pairs", []):
        standard = normalize(str(pair.get("standard", "")))
        if not standard:
            continue
        for alias in pair.get("aliases", []):
            key = normalize(str(alias))
            if key and key != standard:
                alias_map[key] = standard
    return alias_map


def load_rules(rules_dir: Path | None = None) -> Ruleset:
    """从规则目录读取三份 JSON 并合成视图。

    Args:
        rules_dir: 规则目录，默认取包内 `backend/rules`。

    Returns:
        合并后的规则视图。

    Raises:
        FileNotFoundError: 规则文件缺失。
        ValueError: 缺少必要的分数配置。
    """
    base = rules_dir or RULES_DIR
    classifier = json.loads((base / "classifier.json").read_text(encoding="utf-8"))
    synonyms = json.loads((base / "synonym_pairs.json").read_text(encoding="utf-8"))
    naming = json.loads((base / "category_naming.json").read_text(encoding="utf-8"))
    if not classifier.get("recall_scores"):
        raise ValueError("classifier.json 缺少 recall_scores")
    return Ruleset(
        classifier=classifier,
        synonyms=synonyms,
        naming=naming,
        alias_map=_build_alias_map(synonyms),
        scores=classifier["recall_scores"],
        thresholds=classifier["thresholds"],
    )


def apply_aliases(text: str, alias_map: Mapping[str, str]) -> str:
    """把文本里的别名换成标准词形（长别名优先，避免短词切碎长词）。

    Args:
        text: 已归一化的文本。
        alias_map: 别名 → 标准词形。

    Returns:
        替换后的文本。
    """
    result = text
    for alias in sorted(alias_map, key=len, reverse=True):
        if alias in result:
            result = result.replace(alias, alias_map[alias])
    return result
