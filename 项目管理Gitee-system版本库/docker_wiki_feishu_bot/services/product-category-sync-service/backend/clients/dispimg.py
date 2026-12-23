"""解 WPS 表格的 `DISPIMG` 内嵌图片（`=DISPIMG("ID_xxx",1)`）。

WPS 把图片塞在 xlsx 包里的两个**私有部件**，`openpyxl` / `pandas` 都读不到：

- `xl/cellimages.xml`：每张图一个 `cellImage` 节点，内含 `cNvPr name="ID_xxx"` 与 `a:blip r:embed="rIdN"`
- `xl/_rels/cellimages.xml.rels`：`rIdN → media/imageK.png`

所以「单元格里的公式」到「真实图片字节」要走 `ID → rId → media 路径` 两跳。

本模块只做「解包 + 建映射 + 导出到本地」，不判断业务含义（哪张是主产品图由调用方决定）。
"""

from __future__ import annotations

import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from xml.etree import ElementTree

__all__ = ["DispImgIndex", "build_index", "export_images", "resolve_formula_id"]

_CELLIMAGES = "xl/cellimages.xml"
_CELLIMAGES_RELS = "xl/_rels/cellimages.xml.rels"
_ZIP_PREFIX = "xl/"

# WPS 公式形如 `=DISPIMG("ID_A1B2C3",1)`；ID 里不出现双引号。
_DISPIMG_RE = re.compile(r'DISPIMG\s*\(\s*"([^"]+)"', re.IGNORECASE)
_UNSAFE_NAME_RE = re.compile(r'[\\/:*?"<>|\s]+')

# 解包可能撞上的具体异常，不用裸 except。
_ZIP_ERRORS = (zipfile.BadZipFile, KeyError, OSError, ElementTree.ParseError)


@dataclass(frozen=True)
class DispImgIndex:
    """一个 xlsx 内的 DISPIMG 映射。

    Attributes:
        workbook: 来源文件路径。
        images: `图片 ID → xlsx 包内路径`（如 `xl/media/image1.png`）。
    """

    workbook: Path
    images: Mapping[str, str]

    def __post_init__(self) -> None:
        """保证 `images` 是冻结的副本，避免调用方中途改掉映射。"""
        object.__setattr__(self, "images", dict(self.images))

    @property
    def image_ids(self) -> tuple[str, ...]:
        """全部图片 ID（按 xlsx 内出现顺序）。"""
        return tuple(self.images)

    def path_of(self, image_id: str) -> str | None:
        """返回图片 ID 对应的包内路径；未登记返回 None。"""
        return self.images.get(image_id)


def resolve_formula_id(cell_value: str) -> str | None:
    """从单元格公式里抽出图片 ID。

    Args:
        cell_value: 单元格原始值，如 `=DISPIMG("ID_ABC123",1)`。

    Returns:
        图片 ID；不是 DISPIMG 公式时返回 None。
    """
    if not cell_value or "DISPIMG" not in cell_value.upper():
        return None
    matched = _DISPIMG_RE.search(cell_value)
    return matched.group(1) if matched else None


def _localname(tag: str) -> str:
    """去掉 XML 命名空间，只留标签名（WPS 的前缀在不同版本里会变）。"""
    return tag.rsplit("}", 1)[-1]


def _read_rels(archive: zipfile.ZipFile) -> dict[str, str]:
    """读取 `cellimages.xml.rels`，返回 `rId → 包内绝对路径`。

    Args:
        archive: 已打开的 xlsx。

    Returns:
        `rId` 到包内路径的映射；部件缺失时返回空字典。
    """
    if _CELLIMAGES_RELS not in archive.namelist():
        return {}
    root = ElementTree.fromstring(archive.read(_CELLIMAGES_RELS))
    mapping: dict[str, str] = {}
    for node in root:
        rel_id = node.get("Id")
        target = node.get("Target")
        if not rel_id or not target:
            continue
        # Target 可能是 `media/image1.png` 或 `../media/image1.png`，统一折回 xl/ 下。
        cleaned = target.lstrip("/")
        while cleaned.startswith("../"):
            cleaned = cleaned[3:]
        if cleaned.startswith("xl/"):
            mapping[rel_id] = cleaned
        else:
            mapping[rel_id] = _ZIP_PREFIX + cleaned
    return mapping


def _read_cellimages(
    archive: zipfile.ZipFile,
    rels: Mapping[str, str],
) -> dict[str, str]:
    """读取 `cellimages.xml`，返回 `图片 ID → 包内路径`。

    Args:
        archive: 已打开的 xlsx。
        rels: `rId → 包内路径`。

    Returns:
        图片 ID 到包内路径的映射；部件缺失时返回空字典。
    """
    if _CELLIMAGES not in archive.namelist():
        return {}
    root = ElementTree.fromstring(archive.read(_CELLIMAGES))
    images: dict[str, str] = {}
    for node in root.iter():
        if _localname(node.tag) != "cNvPr":
            continue
        image_id = node.get("name") or node.get("descr")
        if not image_id or not image_id.upper().startswith("ID_"):
            continue
        rel_id = _find_embed(node, root)
        target = rels.get(rel_id) if rel_id else None
        if target and image_id not in images:
            images[image_id] = target
    return images


def _find_embed(cnv_pr: ElementTree.Element, root: ElementTree.Element) -> str | None:
    """在 `cNvPr` 的父级 `pic` 里找 `blip` 的 `r:embed`。

    `cellimages.xml` 的结构是 `cellImage > pic > (nvPicPr > cNvPr | blipFill > blip)`，
    元素树没有父指针，所以反过来按 `blip` 找所属 `pic` 再比对 `cNvPr`。

    Args:
        cnv_pr: 目标 `cNvPr` 节点。
        root: 文档根节点。

    Returns:
        `rId`；找不到返回 None。
    """
    wanted = cnv_pr.get("name") or cnv_pr.get("descr")
    for pic in root.iter():
        if _localname(pic.tag) != "pic":
            continue
        names = [
            child.get("name") or child.get("descr")
            for child in pic.iter()
            if _localname(child.tag) == "cNvPr"
        ]
        if wanted not in names:
            continue
        for child in pic.iter():
            if _localname(child.tag) != "blip":
                continue
            for key, value in child.attrib.items():
                if _localname(key) == "embed":
                    return value
    return None


def build_index(xlsx_path: Path | str) -> DispImgIndex:
    """解析一个 xlsx，建立 DISPIMG 映射。

    Args:
        xlsx_path: 工作簿路径。

    Returns:
        映射索引；不是 WPS 表格或没有内嵌图片时 `images` 为空（**不报错**，
        因为普通 xlsx 本来就没有这两个部件）。

    Raises:
        FileNotFoundError: 文件不存在。
    """
    workbook = Path(xlsx_path)
    if not workbook.is_file():
        raise FileNotFoundError(f"找不到工作簿：{workbook}")
    try:
        with zipfile.ZipFile(workbook) as archive:
            rels = _read_rels(archive)
            images = _read_cellimages(archive, rels)
    except _ZIP_ERRORS:
        images = {}
    return DispImgIndex(workbook=workbook, images=images)


def export_images(
    index: DispImgIndex,
    dest_dir: Path | str,
    *,
    order: tuple[str, ...] | None = None,
) -> dict[str, Path]:
    """把索引里的图片解到本地目录。

    文件名用**图片 ID**（已清洗非法字符），不用包内原名 —— 多个工作簿的
    `image1.png` 会互相覆盖。

    Args:
        index: `build_index` 的结果。
        dest_dir: 导出目录，不存在会自动创建。
        order: 期望的导出顺序（通常是单元格出现顺序）；None 表示按索引顺序。
               `order` 里是否有该 ID 决定导出与否，但顺序仍以 `order` 为准。

    Returns:
        `图片 ID → 本地绝对路径`；只包含成功导出的项。
    """
    target = Path(dest_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)
    wanted = order if order is not None else index.image_ids
    exported: dict[str, Path] = {}
    if not index.images:
        return exported
    try:
        with zipfile.ZipFile(index.workbook) as archive:
            for image_id in wanted:
                zip_path = index.images.get(image_id)
                if not zip_path:
                    continue
                member = archive.getinfo(zip_path)
                suffix = Path(zip_path).suffix or ".png"
                filename = _UNSAFE_NAME_RE.sub("_", image_id) + suffix
                destination = target / filename
                with archive.open(member) as source, destination.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
                exported[image_id] = destination
    except _ZIP_ERRORS:
        return exported
    return exported
