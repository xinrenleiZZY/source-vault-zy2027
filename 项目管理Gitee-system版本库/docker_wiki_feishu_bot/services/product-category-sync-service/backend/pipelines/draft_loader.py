"""采购对接表 → `ProductDraft`。

表结构（12 份真实文件实测，2026-12-08）：

- **目标 sheet**：`r1` 里有「产品内容」表头的那张。名字有三种：`Sheet1` /
  `采购对接表` / 具体产品名（如 `万圣节涂色房子小礼盒`），**不能按名字找**。
- **`r1` = 表头**：按表头文字定位列，**不写死列号** —— 不同文件列数不同，
  `材质` 列只有部分文件有（V 列），`产品名` 表头文字很长需前缀匹配。
- **`r2` = 主产品行**：H 列产品名、G 列大货数量、R 列包装细节、V 列材质。
- **`r3..` = 子配件行**：A 列 DISPIMG 图、F 列 `序号.内容` 条目。
- **配件扫描范围 = B:F 列**：部分文件的配件写在 B/C 列，不只在 F 列。
  提示语「子配件不要漏！！！」、ASIN、是否带灯/笔等元数据会被忽略。
- **图片只取 A 列第一张**（用户 2026-12-08 决定），它是主产品图。
- **`components` 只保存配件名**：数量、规格、尺寸与工艺说明留在 `content_lines`，
  不随配件清单下发给视觉节点，避免模型把数量当成必须逐件核对的事实。

`openpyxl` 用 `data_only=False`：要拿 `=DISPIMG("ID_…")` 原始公式，不能要缓存值。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from openpyxl import load_workbook

from ..clients.dispimg import build_index, export_images, resolve_formula_id
from ..models import ProductDraft
from ..utils.text_normalize import as_flag, cell_text, norm_key
from .component_parser import parse_component_name, parse_component_names

__all__ = ["load_draft", "parse_component_name"]

_SHEET_HINT = "产品内容"
_HEADER_MIN_ROW = 1
_COMPONENT_COLUMNS = range(2, 7)  # B:F

# 表头文字 → 内部键。用 `startswith` 匹配，因为表头带大量补充说明。
_HEADER_HINTS: dict[str, str] = {
    "图片": "image", "备注": "remarks", "是否带灯": "light", "是否带笔": "pen",
    "产品内容": "content", "大货数量": "qty", "产品名": "name",
    "包装细节": "packaging", "材质": "material", "工期": "lead_time",
}

def _pick_sheet(workbook: Any) -> Any:
    """找 `r1` 含「产品内容」表头的工作表。

    Args:
        workbook: `openpyxl` 工作簿。

    Returns:
        目标工作表。

    Raises:
        ValueError: 没有任何工作表含该表头（说明不是采购对接表模板）。
    """
    for sheet in workbook.worksheets:
        for cell in sheet[_HEADER_MIN_ROW]:
            if _SHEET_HINT in cell_text(cell.value):
                return sheet
    titles = "、".join(workbook.sheetnames)
    raise ValueError(f"没有找到含「{_SHEET_HINT}」表头的工作表（现有：{titles}）")


def _header_map(sheet: Any) -> dict[str, int]:
    """按表头文字建立「内部键 → 列号」。

    Args:
        sheet: 目标工作表。

    Returns:
        列号映射；缺哪列就没有哪个键。

    Raises:
        ValueError: 缺产品名或产品内容列（这两列是解析的硬前提）。
    """
    mapping: dict[str, int] = {}
    for cell in sheet[1]:
        label = cell_text(cell.value)
        if not label:
            continue
        for hint, key in _HEADER_HINTS.items():
            if key in mapping:
                continue
            if label.startswith(hint):
                mapping[key] = int(cell.column)
                break
    missing = [k for k in ("name", "content") if k not in mapping]
    if missing:
        raise ValueError(f"表头缺少必要列：{', '.join(missing)}")
    return mapping


def _content_rows(sheet: Any, content_col: int) -> tuple[tuple[int, str], ...]:
    """读出 `r2..` 的产品内容条目（跳过空行与占位语）。

    行号一并返回：条目行号**不连续**（中间可能夹着只有备注的行），
    下游 `component_rows` 必须用真实行号，不能靠 `range` 推算。

    Args:
        sheet: 目标工作表。
        content_col: 产品内容列号。

    Returns:
        `(行号, 条目文本)` 元组，保持表格顺序。
    """
    rows: list[tuple[int, str]] = []
    for row in range(2, sheet.max_row + 1):
        text = cell_text(sheet.cell(row=row, column=content_col).value)
        if not text or text.startswith("具体"):
            continue
        rows.append((row, text))
    return tuple(rows)


def _components(lines: Iterable[str], generic_words: Iterable[str]) -> tuple[str, ...]:
    """从条目里抽去重后的配件名（保持首次出现顺序）。"""
    seen: dict[str, None] = {}
    for line in lines:
        for name in parse_component_names(line, generic_words):
            if name not in seen:
                seen[name] = None
    return tuple(seen)


def _component_texts(
    sheet: Any, columns: dict[str, int]
) -> tuple[str, ...]:
    """Read B:F component text and convert light/pen flags to accessories."""
    texts: list[str] = []
    light_col = columns.get("light")
    pen_col = columns.get("pen")
    for row in range(2, sheet.max_row + 1):
        for column in _COMPONENT_COLUMNS:
            value = sheet.cell(row=row, column=column).value
            if column == light_col and as_flag(value):
                texts.append("灯串")
                continue
            if column == pen_col and as_flag(value):
                texts.append("笔")
                continue
            text = cell_text(value)
            if not text or text in {"/", "\\", "是", "否"}:
                continue
            texts.append(text)
    return tuple(texts)


def _first_image_id(sheet: Any, image_col: int) -> str | None:
    """取图片列的**第一张** DISPIMG（主产品图）。"""
    for row in range(2, sheet.max_row + 1):
        value = sheet.cell(row=row, column=image_col).value
        if isinstance(value, str):
            image_id = resolve_formula_id(value)
            if image_id:
                return image_id
    return None


@dataclass(frozen=True)
class _SheetData:
    """一次表格解析的中间结果（各字段含义见 `_read_sheet`）。"""

    product_name: str
    lines: tuple[str, ...]
    component_rows: tuple[int, ...]
    components: tuple[str, ...]
    extras: dict[str, str]
    image_id: str | None
    has_light: bool = False
    has_pen: bool = False


def _read_sheet(path: Path, generic_words: Iterable[str]) -> _SheetData:
    """打开工作簿并把需要的字段一次读出来。

    Args:
        path: 采购对接表路径。
        generic_words: 泛化词表。

    Returns:
        解析出的中间结果。

    Raises:
        ValueError: 找不到目标 sheet、缺列，或主产品行产品名为空。
    """
    workbook = load_workbook(path, data_only=False)
    try:
        sheet = _pick_sheet(workbook)
        columns = _header_map(sheet)
        product_name = cell_text(sheet.cell(row=2, column=columns["name"]).value)
        if not product_name:
            raise ValueError(f"{path.name} 的主产品行（第 2 行）产品名为空")
        content_rows = _content_rows(sheet, columns["content"])
        lines = tuple(text for _row, text in content_rows)
        image_id = _first_image_id(sheet, columns["image"]) if "image" in columns else None
        extras = {
            key: cell_text(sheet.cell(row=2, column=columns[key]).value)
            for key in ("qty", "packaging", "material", "remarks", "lead_time")
            if key in columns
        }
        flags = {
            key: as_flag(sheet.cell(row=2, column=columns[key]).value)
            for key in ("light", "pen")
            if key in columns
        }
        component_texts = _component_texts(sheet, columns)
    finally:
        workbook.close()
    return _SheetData(
        product_name=product_name,
        lines=lines,
        component_rows=tuple(row for row, _line in content_rows),
        components=_components(component_texts, generic_words),
        extras=extras,
        image_id=image_id,
        has_light=flags.get("light", False),
        has_pen=flags.get("pen", False),
    )


def load_draft(
    xlsx_path: Path | str,
    *,
    image_dir: Path | str,
    generic_words: Iterable[str] = (),
) -> ProductDraft:
    """解析一份采购对接表，产出 `ProductDraft`。

    Args:
        xlsx_path: 采购对接表路径。
        image_dir: 产品图导出目录（已存在同名文件会覆盖）。
        generic_words: 泛化词表，用于剔除「说明书 / opp袋」这类非区分性配件。

    Returns:
        填好品名、配件、材质、图片路径与去重键的草稿。

    Raises:
        FileNotFoundError: 文件不存在。
        ValueError: 传的是 WPS/Office 临时锁文件、找不到含「产品内容」的工作表，或缺产品名/内容列。
    """
    path = Path(xlsx_path)
    if not path.is_file():
        raise FileNotFoundError(f"找不到采购对接表：{path}")
    if path.name.startswith("~$"):
        raise ValueError(f"这是 WPS/Office 临时锁文件，不是采购对接表：{path.name}")
    data = _read_sheet(path, generic_words)

    image_paths: tuple[str, ...] = ()
    if data.image_id:
        exported = export_images(build_index(path), image_dir, order=(data.image_id,))
        image_paths = (str(exported[data.image_id]),) if data.image_id in exported else ()

    dedupe = "|".join([norm_key(data.product_name), *sorted(norm_key(c) for c in data.components)])
    return ProductDraft(
        product_name=data.product_name,
        source_file=str(path),
        product_row=2,
        component_rows=data.component_rows,
        content_lines=data.lines,
        components=data.components,
        material=data.extras.get("material", ""),
        has_light=data.has_light,
        has_pen=data.has_pen,
        packaging_notes=data.extras.get("packaging", ""),
        remarks=data.extras.get("remarks", ""),
        bulk_qty=data.extras.get("qty", ""),
        lead_time=data.extras.get("lead_time", ""),
        image_paths=image_paths,
        dedupe_key=dedupe,
    )
