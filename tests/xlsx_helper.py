"""Writes small .xlsx files for the tests, with the standard library only.

The files have the parts that Excel itself writes (content types, workbook,
relationships, one XML file per sheet). Texts go either in the shared string
table, as Excel does, or inline in the cells; numbers are written as numbers.
"""

import zipfile
from xml.sax.saxutils import escape

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def _column(index):
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(ord("A") + rest) + name
    return name


def write_xlsx(path, sheets, shared=True):
    """sheets: {name: [[cell, ...], ...]}; None leaves a cell out, a row
    that is None is left out of the file (as Excel does with empty rows)."""
    strings, index = [], {}

    def cell(ref, value):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f'<c r="{ref}"><v>{value}</v></c>'
        text = escape(str(value))
        if not shared:
            return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'
        if value not in index:
            index[value] = len(strings)
            strings.append(text)
        return f'<c r="{ref}" t="s"><v>{index[value]}</v></c>'

    sheet_xml = []
    for rows in sheets.values():
        body = []
        for r, row in enumerate(rows, start=1):
            if row is None:
                continue
            cells = "".join(cell(f"{_column(c)}{r}", v) for c, v in enumerate(row) if v is not None)
            body.append(f'<row r="{r}">{cells}</row>')
        sheet_xml.append(f'<worksheet xmlns="{MAIN}"><sheetData>{"".join(body)}</sheetData></worksheet>')

    names = list(sheets)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" '
                   f'Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>'
                   + "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>'
                             for i, n in enumerate(names, start=1))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{PKG}">'
                   + "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" '
                             f'Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(names) + 1))
                   + "</Relationships>")
        for i, xml in enumerate(sheet_xml, start=1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
        if shared:
            z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">'
                       + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
