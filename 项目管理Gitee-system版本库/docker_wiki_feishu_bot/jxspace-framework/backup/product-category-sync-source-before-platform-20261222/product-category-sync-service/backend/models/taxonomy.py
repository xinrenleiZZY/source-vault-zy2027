"""类目知识库的领域模型（类目路径 / 单行证据 / 索引）。

本层只做数据结构与归一口径，**不读表、不填合并区**（那是 ``pipelines.taxonomy_index`` 的事）。
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

# 表格里表示「该级没有下级」的写法，统一归一为 None
EMPTY_MARKS: tuple[str, ...] = ("", "/", "／", "-", "—", "－")


def _normalize_level(value: Any) -> str | None:
    """把某一层类目值归一：去空白；空标记一律返回 ``None``。

    Args:
        value: 原始单元格值（可能为 None / 含空白）。

    Returns:
        归一后的类目名，或 ``None`` 表示该级为空。
    """
    if value is None:
        return None
    text = str(value).strip()
    return None if text in EMPTY_MARKS else text


class CategoryPath(BaseModel):
    """类目三元组，``/`` 与空串统一归一为 ``None``。

    Attributes:
        level1: 一级类目（产品本体），必填。
        level2: 二级类目，可为空。
        level3: 三级类目，可为空（三级非必填）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    level1: str
    level2: str | None = None
    level3: str | None = None

    @field_validator("level1")
    @classmethod
    def _check_level1(cls, value: Any) -> str:
        """一级类目必须非空，否则调用方应先把该行排除在知识库之外。"""
        level = _normalize_level(value)
        if level is None:
            raise ValueError("一级类目为空，不能进入知识库")
        return level

    @field_validator("level2", "level3")
    @classmethod
    def _clean_optional(cls, value: Any) -> str | None:
        """二三级类目统一归一口径。"""
        return _normalize_level(value)

    def as_tuple(self) -> tuple[str, ...]:
        """返回去掉空层后的层级元组，便于做集合/相等比较。"""
        levels = (self.level1, self.level2, self.level3)
        return tuple(level for level in levels if level is not None)

    def label(self) -> str:
        """返回可读路径，如 ``磁贴 > 车库磁贴``。"""
        return " > ".join(self.as_tuple())

    def leaf(self) -> str:
        """返回最深一级类目名（用于「必须包含末级类目」的校验）。"""
        levels = self.as_tuple()
        return levels[-1]


class CategoryNode(BaseModel):
    """分类表里的一行 = 一条可复用的类目证据。

    产品品名**不参与召回**，因此这里不保存品名。

    Attributes:
        path: 类目路径。
        fixed_bundle: 该行的固定搭配方案原文（用于 R8 比对与 L3 召回）。
        category_reason: 该行的分类理由（仅留档）。
        row_no: 来源行号（1 基，便于人工回查）。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: CategoryPath
    fixed_bundle: str = ""
    category_reason: str = ""
    row_no: int = Field(ge=1)


class CategoryIndex(BaseModel):
    """类目知识库索引：只包含「一级类目非空」的行。

    Attributes:
        nodes: 已去重的证据行，按来源行号升序。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    nodes: tuple[CategoryNode, ...] = ()

    @property
    def path_count(self) -> int:
        """知识库里的证据行数。"""
        return len(self.nodes)

    @property
    def level1_names(self) -> tuple[str, ...]:
        """去重后的一级类目名，保持首次出现顺序（用于 R2 反查与上限裁剪）。"""
        seen: dict[str, None] = {}
        for node in self.nodes:
            seen.setdefault(node.path.level1, None)
        return tuple(seen)

    def nodes_of_level1(self, level1: str) -> tuple[CategoryNode, ...]:
        """返回某个一级类目下的全部证据行（用于二三级复用）。

        Args:
            level1: 一级类目名（精确匹配）。

        Returns:
            命中的一级类目下的证据行；无命中返回空元组。
        """
        return tuple(node for node in self.nodes if node.path.level1 == level1)
