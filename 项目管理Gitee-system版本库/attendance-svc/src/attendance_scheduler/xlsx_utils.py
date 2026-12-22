from __future__ import annotations

import hashlib
import io
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .calendar_service import column_number


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _column_number(reference: str) -> int:
    match = re.match(r"([A-Z]+)", reference.upper())
    if not match:
        raise ValueError(f"invalid cell reference {reference}")
    return column_number(match.group(1))


class RawXlsxReader:
    def __init__(self, path: Path | str):
        self.path = Path(path)

    def _sheet_path(self, archive: zipfile.ZipFile, sheet_name: str) -> str:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet_id = None
        for sheet in workbook.findall(f".//{{{MAIN_NS}}}sheet"):
            if sheet.attrib.get("name") == sheet_name:
                sheet_id = sheet.attrib.get(f"{{{REL_NS}}}id")
                break
        if not sheet_id:
            raise ValueError(f"sheet {sheet_name!r} not found in {self.path}")

        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = None
        for relation in rels.findall(f"{{{PKG_REL_NS}}}Relationship"):
            if relation.attrib.get("Id") == sheet_id:
                target = relation.attrib.get("Target")
                break
        if not target:
            raise ValueError(f"relationship for sheet {sheet_name!r} not found")
        if target.startswith("/"):
            return target.lstrip("/")
        return posixpath.normpath(posixpath.join("xl", target))

    def _shared_strings(self, archive: zipfile.ZipFile) -> list[str]:
        if "xl/sharedStrings.xml" not in archive.namelist():
            return []
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        values = []
        for item in root.findall(f"{{{MAIN_NS}}}si"):
            values.append(
                "".join(node.text or "" for node in item.findall(f".//{{{MAIN_NS}}}t"))
            )
        return values

    def read_sheet(self, sheet_name: str) -> dict[int, dict[int, str]]:
        with zipfile.ZipFile(self.path) as archive:
            sheet_path = self._sheet_path(archive, sheet_name)
            shared = self._shared_strings(archive)
            root = ET.fromstring(archive.read(sheet_path))
            rows: dict[int, dict[int, str]] = {}
            for row in root.findall(f".//{{{MAIN_NS}}}sheetData/{{{MAIN_NS}}}row"):
                row_number = int(row.attrib["r"])
                values: dict[int, str] = {}
                for cell in row.findall(f"{{{MAIN_NS}}}c"):
                    reference = cell.attrib.get("r", "")
                    col = _column_number(reference)
                    cell_type = cell.attrib.get("t")
                    inline = cell.find(f"{{{MAIN_NS}}}is")
                    value_node = cell.find(f"{{{MAIN_NS}}}v")
                    value = ""
                    if cell_type == "inlineStr" and inline is not None:
                        value = "".join(
                            node.text or ""
                            for node in inline.findall(f".//{{{MAIN_NS}}}t")
                        )
                    elif value_node is not None:
                        raw = value_node.text or ""
                        if cell_type == "s" and raw.isdigit():
                            value = shared[int(raw)]
                        else:
                            value = raw
                    if value != "":
                        values[col] = value
                if values:
                    rows[row_number] = values
            return rows

    def read_cell(self, sheet_name: str, row: int, column: int | str) -> str:
        sheet = self.read_sheet(sheet_name)
        col = column_number(column) if isinstance(column, str) else column
        return sheet.get(row, {}).get(col, "")


def patch_xlsx_cells(
    source: Path | str,
    destination: Path | str,
    sheet_name: str,
    updates: dict[str, str | None],
) -> None:
    source_path = Path(source)
    destination_path = Path(destination)
    destination_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(source_path, "r") as src:
        reader = RawXlsxReader(source_path)
        sheet_path = reader._sheet_path(src, sheet_name)
        members = src.infolist()
        payloads = {info.filename: src.read(info.filename) for info in members}

    raw_sheet = payloads[sheet_path]
    namespaces: list[tuple[str, str]] = []
    for _event, namespace in ET.iterparse(io.BytesIO(raw_sheet), events=("start-ns",)):
        if namespace not in namespaces:
            namespaces.append(namespace)
    for prefix, uri in namespaces:
        if prefix and prefix != "xml":
            ET.register_namespace(prefix, uri)
    ET.register_namespace("", MAIN_NS)

    root = ET.fromstring(raw_sheet)
    sheet_data = root.find(f"{{{MAIN_NS}}}sheetData")
    if sheet_data is None:
        raise ValueError("worksheet has no sheetData")
    row_map = {
        int(row.attrib["r"]): row
        for row in sheet_data.findall(f"{{{MAIN_NS}}}row")
    }

    for reference, value in updates.items():
        match = re.fullmatch(r"([A-Z]+)(\d+)", reference)
        if not match:
            raise ValueError(f"invalid cell reference {reference}")
        col, row_number = column_number(match.group(1)), int(match.group(2))
        row = row_map.get(row_number)
        if row is None:
            row = ET.SubElement(sheet_data, f"{{{MAIN_NS}}}row", {"r": str(row_number)})
            row_map[row_number] = row
        cell = None
        for candidate in row.findall(f"{{{MAIN_NS}}}c"):
            if _column_number(candidate.attrib.get("r", "")) == col:
                cell = candidate
                break
        if cell is None:
            cell = ET.SubElement(row, f"{{{MAIN_NS}}}c", {"r": reference})

        for child_name in ("f", "v", "is"):
            child = cell.find(f"{{{MAIN_NS}}}{child_name}")
            if child is not None:
                cell.remove(child)
        cell.attrib.pop("t", None)

        if value is not None and value != "":
            cell.set("t", "inlineStr")
            inline = ET.SubElement(cell, f"{{{MAIN_NS}}}is")
            text = ET.SubElement(inline, f"{{{MAIN_NS}}}t")
            text.text = value

    payloads[sheet_path] = ET.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True,
    )

    with zipfile.ZipFile(destination_path, "w") as dst:
        for info in members:
            dst.writestr(info, payloads[info.filename])
