"""分类表 → `CategoryIndex`：把飞书在线表读成可召回的知识库 + 待处理产品行。

三条实测约束（都在这里处理掉，不要散落到调用方）：
1. **真表头在第 2 行**，第 1 行是「同步类目链接」URL；公共包的自动检测会给出
   `header_row=1`，必须显式覆盖，否则整表偏移一行。
2. **一级类目按名字去重**：表里 `木板挂饰` / `杯套` / `蜂窝` 各出现两次（合并区
   不连续），按行号去重会把同族算成多成员，导致 `core_word` 判断出错。
3. **节点不含产品品名**：品名只作参考留档，不参与召回，避免「品名像类目」被当证据。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..models import CategoryIndex, CategoryNode, CategoryPath
from ..utils.sheet_cells import (
    EMPTY_MARKS,
    cell_text,
    cell_url,
    fill_merges,
    first_file_token,
    is_blank_level,
)

__all__ = ["PendingGroup", "TaxonomySnapshot", "load_taxonomy", "HEADER_ROW", "COLUMNS"]

# 真表头行（1-based）：第 1 行是同步链接。
HEADER_ROW = 2
_FIRST_DATA_INDEX = HEADER_ROW  # 0-based 索引 = 表头行号

# 表头关键字 → 内部列键。按文字定位而不是写死索引，列顺序变了会立刻报错。
COLUMNS: dict[str, str] = {
    "operator": "操作人",
    "level1": "一级类目",
    "level2": "二级类目",
    "level3": "三级类目",
    "reason": "分类目理由",
    "bundle": "固定搭配",
    "product_name": "产品品名",
    "review": "审核状态",
}

# 可选列：表里没有就不报错（老表可能没「产品效果图」/「采购对接表模板链接」）。
OPTIONAL_COLUMNS: dict[str, str] = {
    "effect_image": "产品效果图",
    "purchase_link": "采购对接表模板链接",
    "lead_time": "工期",
}


@dataclass(frozen=True)
class PendingGroup:
    """一个待分类单元：C 列为空的一条独立产品行。

    Attributes:
        rows: 该产品所在行号（1-based，含表头计数），固定只有一个元素。
        product_name: 该行的产品品名。
        image_token: 「产品效果图」列第一张图的 fileToken（备用图，可空）。
        operator: 「操作人」列文本（定时任务提醒 @ 谁用，可空）。
        purchase_url: 「采购对接表模板链接」列里的链接（可空）。
        lead_time: 「工期」列文本（可空）。
    """

    rows: tuple[int, ...]
    product_name: str
    image_token: str = ""
    operator: str = ""
    purchase_url: str = ""
    lead_time: str = ""


@dataclass(frozen=True)
class TaxonomySnapshot:
    """一次读表的完整产物。

    Attributes:
        index: 已分类路径集合（召回知识库）。
        pending_groups: 待分类组。
        content_sha256: 快照指纹，用于写回前比对表是否被别人改过。
        table_url: 来源表地址。
        row_count: 有内容的数据行数。
        level1_count: 去重后的一级类目数。
    """

    index: CategoryIndex
    pending_groups: tuple[PendingGroup, ...]
    content_sha256: str
    table_url: str
    row_count: int
    level1_count: int


def _header_positions(grid: list[list[Any]]) -> dict[str, int]:
    """按表头文字定位各业务列。

    Args:
        grid: 已填合并区的表数据。

    Returns:
        内部列键 → 0-based 列索引。

    Raises:
        ValueError: 表头缺列（表结构变了，必须人工确认）。
    """
    header = grid[HEADER_ROW - 1] if len(grid) >= HEADER_ROW else []
    positions: dict[str, int] = {}
    for key, hint in COLUMNS.items():
        found = next(
            (
                index
                for index, cell in enumerate(header)
                if cell_text(cell).startswith(hint)
            ),
            None,
        )
        if found is None:
            raise ValueError(f"表头缺少「{hint}」列，表结构可能已变更")
        positions[key] = found
    for key, hint in OPTIONAL_COLUMNS.items():
        found = next(
            (
                index
                for index, cell in enumerate(header)
                if cell_text(cell).startswith(hint)
            ),
            None,
        )
        if found is not None:
            positions[key] = found
    return positions


def _build_index(
    grid: list[list[Any]],
    cols: dict[str, int],
) -> tuple[CategoryIndex, int]:
    """从已填合并区的表里抽出已分类路径集合。

    一级类目按**名字**去重：同名的一级只算一个类目，避免同族被算成多成员。

    Args:
        grid: 表数据。
        cols: 列索引映射。

    Returns:
        `(CategoryIndex, 去重后的一级类目数)`。
    """
    nodes: list[CategoryNode] = []
    seen_paths: set[tuple[str, str, str]] = set()
    seen_level1: list[str] = []

    for index in range(_FIRST_DATA_INDEX, len(grid)):
        row = grid[index]
        if cols["level1"] >= len(row):
            continue
        if is_blank_level(row[cols["level1"]]):
            continue
        level1 = cell_text(row[cols["level1"]])
        level2 = "" if is_blank_level(row[cols["level2"]]) else cell_text(row[cols["level2"]])
        level3 = "" if is_blank_level(row[cols["level3"]]) else cell_text(row[cols["level3"]])
        key = (level1, level2, level3)
        if level1 not in seen_level1:
            seen_level1.append(level1)
        if key in seen_paths:
            continue
        seen_paths.add(key)
        bundle = cell_text(row[cols["bundle"]])
        nodes.append(
            CategoryNode(
                path=CategoryPath(level1=level1, level2=level2, level3=level3),
                fixed_bundle="" if is_blank_level(bundle) else bundle,
                category_reason=cell_text(row[cols["reason"]]),
                row_no=index + 1,
            )
        )
    return CategoryIndex(nodes=tuple(nodes)), len(seen_level1)


def _pending_groups(
    grid: list[list[Any]],
    cols: dict[str, int],
) -> tuple[PendingGroup, ...]:
    """找出「一级类目为空」的全部独立产品行。

    分类表固定一个产品占一行，每行品名不同；不跨行合并，也不依赖合并单元格。
    每一行一级类目为空的非空数据行单独形成一个待分类单元。

    Args:
        grid: 表数据。
        cols: 列索引映射。

    Returns:
        待处理产品行元组，按出现顺序。
    """
    groups: list[PendingGroup] = []
    for index in range(_FIRST_DATA_INDEX, len(grid)):
        row = grid[index]
        filled = any(cell_text(cell) for cell in row)
        classified = cols["level1"] < len(row) and not is_blank_level(row[cols["level1"]])
        if not filled or classified:
            continue
        name = cell_text(row[cols["product_name"]]) if cols["product_name"] < len(row) else ""
        operator_col = cols.get("operator")
        operator = (
            cell_text(row[operator_col])
            if operator_col is not None and operator_col < len(row)
            else ""
        )
        image_col = cols.get("effect_image")
        token = first_file_token(row[image_col]) if image_col is not None and image_col < len(row) else ""
        link_col = cols.get("purchase_link")
        url = cell_url(row[link_col]) if link_col is not None and link_col < len(row) else ""
        lead_col = cols.get("lead_time")
        lead = cell_text(row[lead_col]) if lead_col is not None and lead_col < len(row) else ""
        groups.append(
            PendingGroup(
                rows=(index + 1,),
                product_name=name,
                image_token=token,
                operator=operator,
                purchase_url=url,
                lead_time=lead,
            )
        )
    return tuple(groups)


def load_taxonomy(clients: Any) -> TaxonomySnapshot:
    """读分类表，产出召回知识库与待处理产品行。

    Args:
        clients: `PortalClients`，提供 `reader` 与 `table_url`。

    Returns:
        读表快照。

    Raises:
        ValueError: 表结构变更（缺列）。
        IndexError: 表里找不到任何工作表。
    """
    document = clients.reader.read(clients.table_url)
    if not document.tables:
        raise IndexError(f"表里没有工作表：{clients.table_url}")
    table = document.tables[0]

    grid = [list(row) for row in table.values]
    if len(grid) < _FIRST_DATA_INDEX:
        raise ValueError("表格行数不足，缺少表头")
    fill_merges(grid, (table.metadata or {}).get("merges") or [])
    cols = _header_positions(grid)

    index, level1_count = _build_index(grid, cols)
    pending = _pending_groups(grid, cols)
    row_count = sum(
        1 for row in grid[_FIRST_DATA_INDEX:] if any(cell_text(cell) for cell in row)
    )
    return TaxonomySnapshot(
        index=index,
        pending_groups=pending,
        content_sha256=document.content_sha256,
        table_url=clients.table_url,
        row_count=row_count,
        level1_count=level1_count,
    )
