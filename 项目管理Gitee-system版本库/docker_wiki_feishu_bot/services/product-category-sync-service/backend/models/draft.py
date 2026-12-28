"""采购对接表的领域模型（值对象 / 实体）。

本层只做数据承载与最小校验，**不 import 任何客户端、平台或业务编排模块**。
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class BundleSource(str, Enum):
    """固定搭配里单个配件的证据来源（方案 R8）。

    采购表明确列出的项目标 `purchase_sheet`，图片也可见时标 `both`；
    仅图片看到而采购表未列的独立实物标 `image_fact`。
    """

    PURCHASE_SHEET = "purchase_sheet"
    IMAGE_FACT = "image_fact"
    BOTH = "both"
    PRODUCT_BODY = "product_body"


class BundleItem(BaseModel):
    """固定搭配的最小单元：配件名 + 证据来源。

    Attributes:
        name: 配件名（独立实物，不含表面图案）。
        source: 证据来源，见 ``BundleSource``。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    source: BundleSource


class CategoryNamingRule(BaseModel):
    """类目词序模板：上级核心产品词固定在后，特色词只能作前缀（方案 R4 / R5）。

    Attributes:
        core_word: 上级类目的核心产品词，必须出现在生成值的**末尾**。
        prefix_words: 允许/已见过的前缀特色词。
        template: 词序模板描述，供提示词与校验器共用。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    core_word: str = Field(min_length=1)
    prefix_words: tuple[str, ...] = ()
    template: str = "[特色词][工艺][核心词]"


class ProductDraft(BaseModel):
    """采购对接表里一个产品（主产品行 + 若干子配件行）的结构化结果。

    Attributes:
        product_name: H 列产品名原文，本项目不改写。
        source_file: 来自哪个 xlsx 文件（追溯用）。
        product_row: 主产品行号（1 基）。
        component_rows: 子配件行号（1 基，按表格顺序）。
        content_lines: F 列条目（主产品概述 + ``1.`` ``2.`` … 编号条目）。
        components: 从 ``content_lines`` 抽出的配件名（供 L3 召回与固定搭配）。
        material: 从产品内容文本抽出的材质，抽不到为空串。
        has_light: 采购表 D 列「是否带灯」的布尔归一。
        has_pen: 采购表 E 列「是否带笔」的布尔归一。
        packaging_notes: R 列包装细节，允许为空。
        vendor_notes: S 列供应商交接注意事项，可空。
        remarks: C 列备注（合并区填满后取值）。
        bulk_qty: G 列大货数量，不参与分类。
        lead_time: 采购表「工期」列（主产品行），如 `7-10天`，可空。
        image_paths: A 列 DISPIMG 解出的本地图片路径（主产品图在前）。
        dedupe_key: 标准品名 + 配件集合组成的去重键。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    product_name: str = Field(min_length=1)
    source_file: str
    product_row: int = Field(ge=1)
    component_rows: tuple[int, ...] = ()
    content_lines: tuple[str, ...] = ()
    components: tuple[str, ...] = ()
    material: str = ""
    has_light: bool = False
    has_pen: bool = False
    packaging_notes: str = ""
    vendor_notes: str = ""
    remarks: str = ""
    bulk_qty: str = ""
    lead_time: str = ""
    image_paths: tuple[str, ...] = ()
    dedupe_key: str = ""

    @property
    def has_components(self) -> bool:
        """是否有可用配件条目（决定 L3 召回与固定搭配能否成型）。"""
        return bool(self.components)

    @property
    def has_image(self) -> bool:
        """是否至少解出一张产品图（视觉是强制步骤，无图即无法核对 R8）。"""
        return bool(self.image_paths)
