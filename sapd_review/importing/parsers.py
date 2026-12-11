"""Low-level parsers for BibTeX, RIS and the arXiv Atom feed (the adaptees
of the Adapter pattern).

They know only their file format and return its raw entries, with the
format's own keys (for example 'title' and 'author' in BibTeX, 'TI' and 'AU'
in RIS, 'summary' and 'journal_ref' in arXiv). They know nothing about
Record. We wrote them with the standard library only, so the tool has no
external dependencies.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..errors import ImportFormatError

# --------------------------------------------------------------------------
# BibTeX
# --------------------------------------------------------------------------

_ENTRY_START = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
_FIELD_NAME = re.compile(r"[A-Za-z][\w\-:.+]*")
_MONTHS = {m: m for m in ("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


class BibtexParser:
    """Reads BibTeX text and returns one dict per entry.

    Each dict has 'ENTRYTYPE', 'ID' and one key for each field, in lower case.
    Braces used for capital letters are removed and spaces are collapsed.
    @comment and @preamble are skipped; @string macros are expanded.
    """

    def parse(self, text: str, filename: str = "<text>") -> list[dict]:
        entries: list[dict] = []
        strings: dict[str, str] = dict(_MONTHS)
        pos = 0
        while True:
            match = _ENTRY_START.search(text, pos)
            if match is None:
                break
            entry_type = match.group(1).lower()
            body_start = match.end()
            body_end = self._find_end(text, body_start, match.group(2), filename, match.start())
            body = text[body_start:body_end]
            pos = body_end + 1
            if entry_type in ("comment", "preamble"):
                continue
            if entry_type == "string":
                name, value = self._parse_string_macro(body, strings, filename, text, body_start)
                strings[name] = value
                continue
            key, sep, rest = body.partition(",")
            if not sep or not key.strip():
                raise ImportFormatError(
                    f"{filename}, line {_line_of(text, match.start())}: "
                    f"entry @{entry_type} has no citation key")
            fields = self._parse_fields(rest, strings, filename, text, body_start + len(key) + 1)
            entry = {"ENTRYTYPE": entry_type, "ID": key.strip()}
            entry.update(fields)
            entries.append(entry)
        return entries

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _find_end(text: str, start: int, opener: str, filename: str, entry_pos: int) -> int:
        closer = "}" if opener == "{" else ")"
        depth = 0
        in_quotes = False
        i = start
        while i < len(text):
            ch = text[i]
            if ch == "\\":
                i += 2
                continue
            if ch == '"' and depth == 0 and opener == "{":
                in_quotes = not in_quotes
            elif ch == "{":
                depth += 1
            elif ch == "}":
                if depth == 0 and closer == "}" and not in_quotes:
                    return i
                depth -= 1
            elif ch == ")" and closer == ")" and depth == 0:
                return i
            i += 1
        raise ImportFormatError(
            f"{filename}, line {_line_of(text, entry_pos)}: entry is not closed")

    def _parse_string_macro(self, body, strings, filename, text, offset):
        fields = self._parse_fields(body, strings, filename, text, offset)
        if len(fields) != 1:
            raise ImportFormatError(
                f"{filename}, line {_line_of(text, offset)}: malformed @string")
        return next(iter(fields.items()))

    def _parse_fields(self, body: str, strings: dict, filename: str,
                      text: str, offset: int) -> dict[str, str]:
        fields: dict[str, str] = {}
        i = 0
        n = len(body)
        while True:
            while i < n and (body[i].isspace() or body[i] == ","):
                i += 1
            if i >= n:
                return fields
            name_match = _FIELD_NAME.match(body, i)
            if name_match is None:
                raise ImportFormatError(
                    f"{filename}, line {_line_of(text, offset + i)}: "
                    f"expected a field name, found {body[i]!r}")
            name = name_match.group(0).lower()
            i = name_match.end()
            while i < n and body[i].isspace():
                i += 1
            if i >= n or body[i] != "=":
                raise ImportFormatError(
                    f"{filename}, line {_line_of(text, offset + i)}: "
                    f"field '{name}' has no '='")
            i += 1
            parts: list[str] = []
            while True:
                while i < n and body[i].isspace():
                    i += 1
                value, i = self._read_value(body, i, strings, filename, text, offset)
                parts.append(value)
                while i < n and body[i].isspace():
                    i += 1
                if i < n and body[i] == "#":
                    i += 1
                    continue
                break
            fields[name] = _clean_value("".join(parts))

    @staticmethod
    def _read_value(body, i, strings, filename, text, offset):
        n = len(body)
        if i >= n:
            raise ImportFormatError(
                f"{filename}, line {_line_of(text, offset + i)}: field without value")
        ch = body[i]
        if ch == "{":
            depth = 0
            j = i
            while j < n:
                if body[j] == "\\":
                    j += 2
                    continue
                if body[j] == "{":
                    depth += 1
                elif body[j] == "}":
                    depth -= 1
                    if depth == 0:
                        return body[i + 1:j], j + 1
                j += 1
            raise ImportFormatError(
                f"{filename}, line {_line_of(text, offset + i)}: unbalanced braces")
        if ch == '"':
            depth = 0
            j = i + 1
            while j < n:
                if body[j] == "\\":
                    j += 2
                    continue
                if body[j] == "{":
                    depth += 1
                elif body[j] == "}":
                    depth -= 1
                elif body[j] == '"' and depth == 0:
                    return body[i + 1:j], j + 1
                j += 1
            raise ImportFormatError(
                f"{filename}, line {_line_of(text, offset + i)}: unclosed quotes")
        match = re.match(r"[\w\-:.]+", body[i:])
        if match is None:
            raise ImportFormatError(
                f"{filename}, line {_line_of(text, offset + i)}: invalid value")
        token = match.group(0)
        if token.isdigit():
            return token, i + len(token)
        if token.lower() in strings:
            return strings[token.lower()], i + len(token)
        raise ImportFormatError(
            f"{filename}, line {_line_of(text, offset + i)}: unknown @string macro '{token}'")


def _clean_value(value: str) -> str:
    value = value.replace("{", "").replace("}", "")
    return " ".join(value.split())


# --------------------------------------------------------------------------
# RIS
# --------------------------------------------------------------------------

_RIS_LINE = re.compile(r"^([A-Z][A-Z0-9])  -(?: (.*))?$")


class RisParser:
    """Reads RIS text and returns one dict per record.

    Keys are the two-letter RIS tags; every value is a list, because tags
    such as AU can repeat. A record starts with TY and ends with ER.
    """

    def parse(self, text: str, filename: str = "<text>") -> list[dict]:
        records: list[dict] = []
        current: dict | None = None
        last_tag: str | None = None
        start_line = 0
        for number, raw in enumerate(text.splitlines(), start=1):
            line = raw.rstrip().lstrip("﻿")
            if not line:
                continue
            match = _RIS_LINE.match(line)
            if match is None:
                if current is not None and last_tag is not None:
                    current[last_tag][-1] = (current[last_tag][-1] + " " + line.strip()).strip()
                    continue
                raise ImportFormatError(f"{filename}, line {number}: not a RIS line: {line!r}")
            tag, value = match.group(1), (match.group(2) or "").strip()
            if tag == "TY":
                if current is not None:
                    raise ImportFormatError(
                        f"{filename}, line {number}: new record starts before ER "
                        f"of the record at line {start_line}")
                current = {"TY": [value]}
                start_line = number
                last_tag = "TY"
            elif tag == "ER":
                if current is None:
                    raise ImportFormatError(f"{filename}, line {number}: ER without TY")
                records.append(current)
                current = None
                last_tag = None
            else:
                if current is None:
                    raise ImportFormatError(
                        f"{filename}, line {number}: tag {tag} outside a record")
                current.setdefault(tag, []).append(value)
                last_tag = tag
        if current is not None:
            raise ImportFormatError(
                f"{filename}: the record at line {start_line} is not closed with ER")
        return records


# --------------------------------------------------------------------------
# arXiv API (Atom 1.0 feed)
# --------------------------------------------------------------------------

_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV = "{http://arxiv.org/schemas/atom}"
_OPENSEARCH = "{http://a9.com/-/spec/opensearch/1.1/}"


class ArxivAtomParser:
    """Reads the Atom feed returned by the arXiv API (export.arxiv.org/api/query).

    Returns one dict per <entry> with the keys 'id', 'title', 'summary',
    'published', 'authors', 'doi' and 'journal_ref' ('doi' and 'journal_ref'
    are present only when the authors gave them to arXiv). After parse(),
    total_results holds the value of <opensearch:totalResults>: the number of
    results of the whole query, not only of this page.
    """

    def __init__(self) -> None:
        self.total_results: int | None = None

    def parse(self, text: str, filename: str = "<text>") -> list[dict]:
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ImportFormatError(f"{filename}: not valid XML ({exc})") from None
        if root.tag != f"{_ATOM}feed":
            raise ImportFormatError(f"{filename}: not an Atom feed from the arXiv API")
        total = root.findtext(f"{_OPENSEARCH}totalResults")
        self.total_results = int(total) if total and total.strip().isdigit() else None

        entries = []
        for number, entry in enumerate(root.findall(f"{_ATOM}entry"), start=1):
            entry_id = (entry.findtext(f"{_ATOM}id") or "").strip()
            if "/api/errors" in entry_id:
                message = " ".join((entry.findtext(f"{_ATOM}summary") or "").split())
                raise ImportFormatError(f"{filename}: the arXiv API returned an error: {message}")
            entries.append({
                "id": entry_id,
                "title": entry.findtext(f"{_ATOM}title") or "",
                "summary": entry.findtext(f"{_ATOM}summary") or "",
                "published": entry.findtext(f"{_ATOM}published") or "",
                "authors": [(a.findtext(f"{_ATOM}name") or "").strip()
                            for a in entry.findall(f"{_ATOM}author")],
                "doi": (entry.findtext(f"{_ARXIV}doi") or "").strip() or None,
                "journal_ref": " ".join((entry.findtext(f"{_ARXIV}journal_ref") or "").split()),
                "position": number,
            })
        return entries
