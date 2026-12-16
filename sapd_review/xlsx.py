"""Reading the cells of an Excel workbook (.xlsx) with the standard library.

An .xlsx file is a ZIP archive of XML files (Office Open XML, ECMA-376):
xl/workbook.xml lists the sheets, xl/_rels/workbook.xml.rels names the file of
each sheet, and xl/sharedStrings.xml holds the texts that the cells refer to.
Only the values are read: formulas give their last computed value, and the
formatting is ignored.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .errors import ReviewError

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def _tag(name: str) -> str:
    return f"{{{_MAIN}}}{name}"


def _text(node: ET.Element | None) -> str:
    """Text of a string item, also when it is split in formatted runs."""
    if node is None:
        return ""
    return "".join(t.text or "" for t in node.iter(_tag("t")))


def _column(ref: str) -> int:
    """Zero-based column of a cell reference such as 'AB12'."""
    letters = re.match(r"[A-Z]+", ref)
    if not letters:
        raise ValueError(ref)
    number = 0
    for ch in letters.group(0):
        number = number * 26 + ord(ch) - ord("A") + 1
    return number - 1


def sheet_names(path: Path) -> list[str]:
    with _open(path) as archive:
        return [name for name, _ in _sheets(archive)]


def read_sheets(path: Path) -> dict[str, list[list[str]]]:
    """Every sheet of the workbook, in order: name -> rows of cell texts."""
    with _open(path) as archive:
        shared = _shared_strings(archive)
        targets = _targets(archive)
        result = {}
        for name, rel_id in _sheets(archive):
            if rel_id not in targets:
                raise ReviewError(f"{Path(path).name}: sheet '{name}' has no data file")
            result[name] = _rows(ET.fromstring(archive.read(targets[rel_id])), shared)
        return result


def _open(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except FileNotFoundError:
        raise ReviewError(f"file not found: {path}") from None
    except zipfile.BadZipFile:
        raise ReviewError(f"{Path(path).name}: not an Excel .xlsx file") from None


def _sheets(archive: zipfile.ZipFile) -> list[tuple[str, str]]:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    sheets = workbook.find(_tag("sheets"))
    return [(s.get("name"), s.get(f"{{{_REL}}}id")) for s in (sheets if sheets is not None else [])]


def _targets(archive: zipfile.ZipFile) -> dict[str, str]:
    rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {}
    for rel in rels.iter(f"{{{_PKG}}}Relationship"):
        target = rel.get("Target", "")
        targets[rel.get("Id")] = (target.lstrip("/") if target.startswith("/")
                                  else posixpath.normpath(posixpath.join("xl", target)))
    return targets


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    table = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    return [_text(item) for item in table.findall(_tag("si"))]


def _rows(sheet: ET.Element, shared: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in sheet.iter(_tag("row")):
        number = row.get("r")
        if number and number.isdigit():  # rows with no cells are not written: keep the numbering
            while len(rows) < int(number) - 1:
                rows.append([])
        values: dict[int, str] = {}
        for position, cell in enumerate(row.findall(_tag("c"))):
            ref = cell.get("r")
            column = _column(ref) if ref else position
            kind = cell.get("t")
            if kind == "inlineStr":
                value = _text(cell.find(_tag("is")))
            else:
                v = cell.find(_tag("v"))
                raw = v.text if v is not None and v.text is not None else ""
                if kind == "s":
                    value = shared[int(raw)] if raw else ""
                elif kind == "b":
                    value = "TRUE" if raw == "1" else "FALSE"
                else:
                    value = raw
            values[column] = value
        width = max(values) + 1 if values else 0
        rows.append([values.get(i, "") for i in range(width)])
    return rows
