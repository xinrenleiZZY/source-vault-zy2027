"""给本轮待分类行补空列：产品品名 / 工期 / 产品效果图（只填空格，跟随 DRY_RUN）。

- 「产品品名」空 → 用采购表产品名补；「工期」空 → 用采购表「工期」补
  （走 `SpreadsheetWriter.write_column_by_row(skip_filled=True)`，已有值不覆盖）。
- 「产品效果图」没有图 → 把采购对接表第一张图写进该单元格
  （走 `ImageTransferService.write_sheet_image`）。
- 列位置按表头文字定位（产品品名 / 工期 / 产品效果图），不写死列字母。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from automation_portal_common.errors import FeishuError
from automation_portal_common.feishu import ImageSource, ImageTransferService, column_letter

from ..utils.sheet_cells import cell_text, fill_merges, first_file_token
from .ruleset import Ruleset
from .taxonomy_index import PendingGroup
from .writeback import resolve_target

__all__ = ["FillPlan", "FillReport", "fill_blank_cells", "plan_fills"]

_HEADER_HINTS: dict[str, str] = {
    "name": "产品品名",
    "lead_time": "工期",
    "effect_image": "产品效果图",
}
_FILL_ERRORS = (FeishuError, OSError, ValueError)
_EMPTY_CELLS: Mapping[str, Any] = {"planned": 0, "written": 0, "skipped": 0, "mismatches": 0}


@dataclass(frozen=True)
class FillPlan:
    """本轮要补的格子。

    Attributes:
        names: 行号 → 产品品名。
        lead_times: 行号 → 工期。
        images: `(行号, 本地图片路径)`；图片列原本没图的才进来。
    """

    names: Mapping[int, str] = field(default_factory=dict)
    lead_times: Mapping[int, str] = field(default_factory=dict)
    images: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True)
class FillReport:
    """补列结果：`cells` 是两列文本的写回统计，`images` 是逐张图的结果。"""

    dry_run: bool
    cells: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    images: tuple[Mapping[str, Any], ...] = ()

    def as_fields(self) -> dict[str, Any]:
        """日志与 `runs/<round>.json` 共用的摘要字段。"""
        planned = sum(int(item.get("planned", 0)) for item in self.cells.values())
        written = sum(int(item.get("written", 0)) for item in self.cells.values())
        planned += sum(int(item.get("planned", 0)) for item in self.images)
        written += sum(int(item.get("written", 0)) for item in self.images)
        return {
            "dry_run": self.dry_run,
            "planned": planned,
            "written": written,
            "images": len(self.images),
        }


def _grid(document: Any) -> list[list[Any]]:
    """读第一张表的二维网格并填充合并单元格。"""
    table = document.tables[0]
    grid = [list(row) for row in table.values]
    fill_merges(grid, (table.metadata or {}).get("merges") or [])
    return grid


def _cell(grid: Sequence[Sequence[Any]], row_no: int, index: int) -> Any:
    """按 1 基行号取单元格值（越界返回 None）。"""
    row = grid[row_no - 1] if 0 <= row_no - 1 < len(grid) else ()
    return row[index] if 0 <= index < len(row) else None


def _column_indexes(grid: Sequence[Sequence[Any]], header_row: int) -> dict[str, int]:
    """按表头文字定位要补的三列（0 基索引）。

    用 `startswith` 而不是 `in`：G 列表头是长句「固定搭配方案：…不影响工期…」，
    用 `in` 会把「工期」错认到 G 列。
    """
    header = grid[header_row - 1] if len(grid) >= header_row else []
    out: dict[str, int] = {}
    for key, hint in _HEADER_HINTS.items():
        found = next(
            (i for i, cell in enumerate(header) if cell_text(cell).startswith(hint)), None
        )
        if found is not None:
            out[key] = found
    return out


def plan_fills(
    grid: Sequence[Sequence[Any]],
    columns: Mapping[str, int],
    groups: Sequence[PendingGroup],
    drafts: Mapping[str, Any],
) -> FillPlan:
    """按「单元格本来就空」的规则算出本轮要补的值。

    Args:
        grid: 分类表二维网格（1 基行号取 `[row_no - 1]`）。
        columns: `_column_indexes` 的结果。
        groups: 本轮待分类行（品名已回填）。
        drafts: 产品名 → 采购表草稿。

    Returns:
        待补的文本列与图片清单。
    """
    names: dict[int, str] = {}
    leads: dict[int, str] = {}
    images: list[tuple[int, str]] = []
    name_idx = columns.get("name")
    lead_idx = columns.get("lead_time")
    image_idx = columns.get("effect_image")
    for group in groups:
        draft = drafts.get(group.product_name)
        if draft is None:
            continue
        for row_no in group.rows:
            if name_idx is not None and draft.product_name:
                if not cell_text(_cell(grid, row_no, name_idx)):
                    names[row_no] = draft.product_name
            if lead_idx is not None and draft.lead_time:
                if not cell_text(_cell(grid, row_no, lead_idx)):
                    leads[row_no] = draft.lead_time
            if image_idx is not None and draft.image_paths:
                if not first_file_token(_cell(grid, row_no, image_idx)):
                    images.append((row_no, str(draft.image_paths[0])))
    return FillPlan(names=names, lead_times=leads, images=tuple(images))


def _write_text(
    writer: Any,
    token: str,
    sheet_id: str,
    grid: Sequence[Sequence[Any]],
    columns: Mapping[str, int],
    *,
    key: str,
    header_row: int,
    cells: Mapping[int, str],
    dry_run: bool,
) -> Mapping[str, Any]:
    """写一列文本（只填空格）。"""
    index = columns.get(key)
    if index is None or not cells:
        return dict(_EMPTY_CELLS)
    header = cell_text(_cell(grid, header_row, index))
    return writer.write_column_by_row(
        token,
        sheet_id,
        column_letter(index + 1),
        dict(cells),
        skip_filled=True,
        dry_run=dry_run,
        verify=True,
        expect_header=header or None,
        header_row=header_row,
    )


def _write_images(
    clients: Any,
    token: str,
    sheet_id: str,
    column: int,
    images: Sequence[tuple[int, str]],
    *,
    dry_run: bool,
) -> tuple[Mapping[str, Any], ...]:
    """逐张把采购表第一张图写进「产品效果图」单元格（1 基行/列号）。"""
    service = ImageTransferService(clients.reader.api, media=clients.media)
    out: list[Mapping[str, Any]] = []
    for row_no, path in images:
        try:
            source = ImageSource.from_path(path)
            report = service.write_sheet_image(
                token,
                sheet_id,
                row_no,
                column,
                source,
                dry_run=dry_run,
                confirm=not dry_run,
                verify=not dry_run,
            )
        except _FILL_ERRORS as exc:
            out.append({"row": row_no, "planned": 1, "written": 0, "error": str(exc)})
            continue
        out.append(
            {
                "row": row_no,
                "planned": int(report.get("planned", 1)),
                "written": int(report.get("written", 0)),
                "verified": report.get("verified"),
            }
        )
    return tuple(out)


def fill_blank_cells(
    clients: Any,
    *,
    groups: Sequence[PendingGroup],
    drafts: Mapping[str, Any],
    rules: Ruleset,
    dry_run: bool,
    logger: Any = None,
) -> FillReport:
    """给本轮待分类行补空列（品名 / 工期 / 效果图）。

    Args:
        clients: `PortalClients`（`reader` / `writer` / `media` / `table_url`）。
        groups: 本轮待分类行（品名已回填）。
        drafts: 产品名 → 采购表草稿。
        rules: 规则视图（读 `header_row`）。
        dry_run: 是否只试算；True 时只统计、不写任何格子。
        logger: 日志器；None 时不记。

    Returns:
        补列结果。
    """
    document = clients.reader.read(clients.table_url)
    token, sheet_id, _headers = resolve_target(document, rules=rules)
    grid = _grid(document)
    header_row = int(rules.classifier.get("header_row", 2))
    columns = _column_indexes(grid, header_row)
    plan = plan_fills(grid, columns, groups, drafts)
    cells: dict[str, Mapping[str, Any]] = {}
    for key, values in (("name", plan.names), ("lead_time", plan.lead_times)):
        cells[key] = _write_text(
            clients.writer,
            token,
            sheet_id,
            grid,
            columns,
            key=key,
            header_row=header_row,
            cells=values,
            dry_run=dry_run,
        )
    image_report: tuple[Mapping[str, Any], ...] = ()
    image_idx = columns.get("effect_image")
    if plan.images and image_idx is not None:
        image_report = _write_images(
            clients, token, sheet_id, image_idx + 1, plan.images, dry_run=dry_run
        )
    report = FillReport(dry_run=dry_run, cells=cells, images=image_report)
    if logger is not None:
        logger.info("补空列", **report.as_fields())
    return report
